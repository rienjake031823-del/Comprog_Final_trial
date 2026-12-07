from flask import Flask, render_template

app = Flask(__name__)


@app.get("/")
def home():
    return render_template(
        "index.html",
        student_name="Riel Jake Castillo",
        account_name="TUPM-26-7929",
    )


if __name__ == "__main__":
    app.run(debug=True)
