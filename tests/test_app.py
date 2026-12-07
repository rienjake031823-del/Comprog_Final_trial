import io
import json
import os
import tempfile
import unittest

from sqlalchemy import select
from werkzeug.security import check_password_hash, generate_password_hash

from app import ResearchDataset, User, create_app, db


# Synthetic fixture for automated route tests only; never used as research data.
CSV_CONTENT = (
    "participant_id,session_id,time_seconds,heart_rate_bpm,activity_phase\n"
    "P01,S01,0,90,exercise\n"
    "P01,S01,60,150,exercise\n"
    "P01,S01,120,148,recovery\n"
    "P01,S01,150,130,recovery\n"
    "P01,S01,178,120,recovery\n"
    "p01,s01,178,121,recovery\n"
    "P01,S01,190,117,recovery\n"
    "P01,S01,200,300,recovery\n"
)


class ResearchAppTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        instance_path = self.temporary.name
        database_path = os.path.join(instance_path, "test.db").replace("\\", "/")
        self.app = create_app(
            {
                "TESTING": True,
                "SECRET_KEY": "test-key-not-for-production",
                "SQLALCHEMY_DATABASE_URI": f"sqlite:///{database_path}",
                "RESEARCH_DATA_DIR": os.path.join(instance_path, "research_data"),
                "WTF_CSRF_ENABLED": False,
            },
            instance_path=instance_path,
        )
        self.client = self.app.test_client()
        with self.app.app_context():
            user = User(
                name="Riel Jake Castillo",
                email="riel@example.org",
                password_hash=generate_password_hash("correct-horse-battery"),
            )
            db.session.add(user)
            db.session.commit()
            self.user_id = user.id

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()
            db.engine.dispose()
        self.temporary.cleanup()

    def login(self):
        return self.client.post(
            "/login",
            data={"email": "riel@example.org", "password": "correct-horse-battery"},
        )

    def upload(self, content=CSV_CONTENT, filename="observations.csv", **overrides):
        form_data = {
            "title": "Recovery observations",
            "source_url": "https://example.org/test-fixture",
            "license_info": "Automated test fixture only; not a research license",
            "activity_method": "Synthetic route-test rows; not a measurement protocol.",
            "file": (io.BytesIO(content.encode("utf-8")), filename),
        }
        form_data.update(overrides)
        return self.client.post(
            "/datasets", data=form_data, content_type="multipart/form-data"
        )

    def test_registration_hashes_password_and_authenticates(self):
        response = self.client.post(
            "/register",
            data={
                "name": "New Researcher",
                "email": "new@example.org",
                "password": "a-long-test-password",
            },
        )
        self.assertEqual(response.status_code, 302)
        with self.app.app_context():
            user = db.session.scalar(select(User).where(User.email == "new@example.org"))
            self.assertIsNotNone(user)
            self.assertNotEqual(user.password_hash, "a-long-test-password")
            self.assertTrue(check_password_hash(user.password_hash, "a-long-test-password"))
        self.assertEqual(self.client.get("/dashboard").status_code, 200)

    def test_dashboard_requires_login_and_csrf_protects_posts(self):
        page = self.client.get("/")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"BIO-01", page.data)
        self.assertIn(b"TUPM-26-7929", page.data)
        unauthenticated = self.client.get("/dashboard")
        self.assertEqual(unauthenticated.status_code, 302)
        self.assertIn("/login", unauthenticated.headers["Location"])
        self.app.config["WTF_CSRF_ENABLED"] = True
        response = self.client.post(
            "/register",
            data={"name": "No token", "email": "no-token@example.org", "password": "long-password"},
        )
        self.assertEqual(response.status_code, 400)

    def test_upload_generates_private_analysis_plots_animations_and_csv(self):
        self.login()
        response = self.upload()
        self.assertEqual(response.status_code, 302)
        location = response.headers["Location"]
        dataset_id = int(location.rstrip("/").split("/")[-1])

        page = self.client.get(location + "?participant=P01")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"28.0", page.data)
        self.assertIn(b"Recovery trace playback", page.data)
        self.assertIn(b"HRR60", page.data)
        self.assertIn(b'"seconds": 58.0', page.data)
        self.assertEqual(self.client.get(location + "?participant=MISSING").status_code, 400)
        dashboard = self.client.get("/dashboard")
        self.assertIn(b"Recovery observations", dashboard.data)
        with self.app.app_context():
            dataset = db.session.get(ResearchDataset, dataset_id)
            self.assertEqual(dataset.user_id, self.user_id)
            report = json.loads(dataset.cleaning_report)
            self.assertEqual(report["input_rows"], 8)
            self.assertEqual(report["retained_rows"], 6)
            self.assertEqual(report["duplicate_rows"], 1)
            self.assertEqual(report["invalid_rows"], 1)

        plot_titles = {
            "recovery": b"Measured heart rate during first 60 seconds",
            "hrr60": b"Observed heart-rate decrease by 60 seconds",
            "phase": b"Mean measured heart rate by activity phase",
        }
        for chart_name, title in plot_titles.items():
            chart = self.client.get(
                f"/datasets/{dataset_id}/plots/{chart_name}.svg?participant=P01"
            )
            self.assertEqual(chart.status_code, 200)
            self.assertIn(b"<svg", chart.data)
            self.assertIn(title.lower(), chart.data.lower())
            self.assertTrue(chart.headers["Cache-Control"].startswith("private"))

        downloaded = self.client.get(
            f"/datasets/{dataset_id}/cleaned.csv?participant=P01"
        )
        self.assertEqual(downloaded.status_code, 200)
        self.assertIn(b"heart_rate_bpm", downloaded.data)
        self.assertIn(b"recovery_elapsed_seconds", downloaded.data)
        self.assertEqual(downloaded.data.count(b"\n"), 7)

    def test_upload_requires_documented_activity_method_and_csv_only(self):
        self.login()
        response = self.upload(activity_method="")
        self.assertEqual(response.status_code, 302)
        self.assertIn(b"This field is required.", self.client.get(response.headers["Location"]).data)

        response = self.upload(filename="not-a-csv.txt")
        self.assertEqual(response.status_code, 302)
        self.assertIn(b"Choose a CSV file", self.client.get(response.headers["Location"]).data)

    def test_each_session_requires_measured_exercise_and_recovery(self):
        self.login()
        content = (
            "participant_id,session_id,time_seconds,heart_rate_bpm,activity_phase\n"
            "P01,S01,0,90,exercise\n"
            "P01,S01,120,140,recovery\n"
            "P02,S02,0,80,rest\n"
            "P02,S02,120,100,recovery\n"
        )
        response = self.upload(content=content)
        self.assertEqual(response.status_code, 302)
        with self.app.app_context():
            self.assertIsNone(db.session.scalar(select(ResearchDataset.id)))
        self.assertIn(
            b"Each participant/session needs measured exercise and recovery rows.",
            self.client.get(response.headers["Location"]).data,
        )

    def test_dataset_outputs_are_private_to_the_owner(self):
        self.login()
        response = self.upload()
        dataset_id = int(response.headers["Location"].rstrip("/").split("/")[-1])
        self.client.post("/logout")

        with self.app.app_context():
            other = User(
                name="Other",
                email="other@example.org",
                password_hash=generate_password_hash("other-password"),
            )
            db.session.add(other)
            db.session.commit()
        self.client.post(
            "/login",
            data={"email": "other@example.org", "password": "other-password"},
        )
        self.assertEqual(self.client.get(f"/datasets/{dataset_id}").status_code, 404)
        self.assertEqual(
            self.client.get(f"/datasets/{dataset_id}/plots/recovery.svg").status_code,
            404,
        )
        anonymous = self.app.test_client()
        self.assertEqual(anonymous.get(f"/datasets/{dataset_id}/cleaned.csv").status_code, 302)


if __name__ == "__main__":
    unittest.main()
