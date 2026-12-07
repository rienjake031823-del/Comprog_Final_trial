document.addEventListener("click", (event) => {
    const link = event.target.closest("a[data-transition]");
    if (!link || event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || link.target || link.origin !== window.location.origin) {
        return;
    }
    event.preventDefault();
    document.body.classList.add("is-leaving");
    window.setTimeout(() => window.location.assign(link.href), 150);
});

document.querySelectorAll("form[data-exit-form]").forEach((form) => {
    form.addEventListener("submit", (event) => {
        if (form.dataset.submitting === "true") return;
        event.preventDefault();
        form.dataset.submitting = "true";
        document.body.classList.add("is-leaving");
        window.setTimeout(() => form.submit(), 150);
    });
});

document.querySelectorAll("form[data-auth-form]").forEach((form) => {
    form.addEventListener("submit", (event) => {
        if (form.dataset.submitting === "true" || !form.reportValidity()) return;
        event.preventDefault();
        form.dataset.submitting = "true";
        document.body.classList.add("is-leaving");
        window.setTimeout(() => form.submit(), 150);
    });
});

const animationDataElement = document.querySelector("#recovery-animation-data");
let animationData = { traces: [], sessions: [] };
if (animationDataElement) {
    try {
        animationData = JSON.parse(animationDataElement.textContent);
    } catch (error) {
        console.error("Could not read the selected recovery observations.", error);
    }
}

const colors = ["#5879d5", "#c7834d", "#418878", "#9d5da5", "#3985a8", "#bc6681"];
const states = new Map();
let frameHandle = null;

function drawAxes(context, title, xLabel, yLabel, yMin, yMax, xEnd, xLabelEnd) {
    const { width, height } = context.canvas;
    const chart = { left: 58, right: 20, top: 38, bottom: 46 };
    chart.width = width - chart.left - chart.right;
    chart.height = height - chart.top - chart.bottom;
    context.clearRect(0, 0, width, height);
    context.fillStyle = "#ffffff";
    context.fillRect(0, 0, width, height);
    context.fillStyle = "#17233c";
    context.font = "bold 13px Segoe UI";
    context.fillText(title, chart.left, 22);
    context.font = "10px Segoe UI";
    for (let index = 0; index <= 4; index += 1) {
        const value = yMin + (yMax - yMin) * index / 4;
        const y = chart.top + chart.height * (1 - index / 4);
        context.strokeStyle = "#e6eaf2";
        context.beginPath();
        context.moveTo(chart.left, y);
        context.lineTo(width - chart.right, y);
        context.stroke();
        context.fillStyle = "#536078";
        context.textAlign = "right";
        context.fillText(value.toFixed(0), chart.left - 7, y + 3);
    }
    context.textAlign = "center";
    context.fillText(xLabel, chart.left + chart.width / 2, height - 6);
    context.textAlign = "left";
    context.fillText("0", chart.left, height - chart.bottom + 15);
    context.textAlign = "right";
    context.fillText(xLabelEnd, width - chart.right, height - chart.bottom + 15);
    context.save();
    context.translate(13, chart.top + chart.height / 2);
    context.rotate(-Math.PI / 2);
    context.textAlign = "center";
    context.fillText(yLabel, 0, 0);
    context.restore();
    return {
        chart,
        x: (value) => chart.left + value / xEnd * chart.width,
        y: (value) => chart.top + (1 - (value - yMin) / (yMax - yMin)) * chart.height,
    };
}

function drawRecovery(state) {
    const context = state.canvas.getContext("2d");
    const axes = drawAxes(
        context,
        "Measured recovery heart rate",
        "Seconds since recovery began",
        "Heart rate (bpm)",
        30,
        220,
        60,
        "60 s",
    );
    const traces = new Map();
    for (const point of animationData.traces) {
        const key = `${point.participant_id} · ${point.session_id}`;
        if (!traces.has(key)) traces.set(key, []);
        traces.get(key).push(point);
    }
    let visible = 0;
    let sessionsShown = 0;
    let latest = null;
    [...traces.entries()].forEach(([label, points], index) => {
        const shown = points.filter((point) => point.seconds <= state.progress);
        if (!shown.length) return;
        sessionsShown += 1;
        visible += shown.length;
        latest = shown[shown.length - 1];
        context.strokeStyle = colors[index % colors.length];
        context.fillStyle = colors[index % colors.length];
        context.lineWidth = 2;
        context.beginPath();
        shown.forEach((point, pointIndex) => {
            const x = axes.x(point.seconds);
            const y = axes.y(point.heart_rate_bpm);
            if (pointIndex === 0) context.moveTo(x, y);
            else context.lineTo(x, y);
        });
        context.stroke();
        for (const point of shown) {
            context.beginPath();
            context.arc(axes.x(point.seconds), axes.y(point.heart_rate_bpm), 2.8, 0, Math.PI * 2);
            context.fill();
        }
        if (index < 3) {
            context.font = "9px Segoe UI";
            context.textAlign = "left";
            context.fillText(label, axes.chart.left + 5, axes.chart.top + 13 + index * 12);
        }
    });
    const output = document.querySelector('[data-readout="recovery"]');
    if (output) {
        output.textContent = `${state.progress.toFixed(0)} s shown · ${visible} measured points from ${sessionsShown} sessions${latest ? ` · latest ${latest.heart_rate_bpm} bpm` : ""}`;
    }
}

function drawHrr60(state) {
    const context = state.canvas.getContext("2d");
    const values = animationData.sessions.filter((item) => item.hrr60_bpm !== null);
    const revealCount = Math.min(values.length, Math.floor(state.progress));
    const shown = values.slice(0, revealCount);
    let min = 0;
    let max = 0;
    for (const item of values) {
        min = Math.min(min, item.hrr60_bpm);
        max = Math.max(max, item.hrr60_bpm);
    }
    if (max - min < 1) {
        min -= 1;
        max += 1;
    }
    const padding = (max - min) * 0.1;
    min -= padding;
    max += padding;
    const { width, height } = context.canvas;
    const left = 58;
    const right = 18;
    const top = 38;
    const bottom = 52;
    const chartWidth = width - left - right;
    const chartHeight = height - top - bottom;
    context.clearRect(0, 0, width, height);
    context.fillStyle = "#fff";
    context.fillRect(0, 0, width, height);
    context.fillStyle = "#17233c";
    context.font = "bold 13px Segoe UI";
    context.fillText("Observed session HRR60", left, 22);
    const y = (value) => top + (1 - (value - min) / (max - min)) * chartHeight;
    const zeroY = y(0);
    context.strokeStyle = "#8994a8";
    context.beginPath();
    context.moveTo(left, zeroY);
    context.lineTo(width - right, zeroY);
    context.stroke();
    context.fillStyle = "#536078";
    context.font = "10px Segoe UI";
    context.textAlign = "right";
    context.fillText(`${max.toFixed(0)} bpm`, left - 5, top + 4);
    context.fillText(`${min.toFixed(0)} bpm`, left - 5, top + chartHeight);
    const slot = chartWidth / Math.max(1, values.length);
    const barWidth = Math.max(2, Math.min(26, slot * 0.62));
    shown.forEach((item, index) => {
        const value = item.hrr60_bpm;
        const barTop = Math.min(y(value), zeroY);
        context.fillStyle = colors[index % colors.length];
        context.fillRect(left + slot * index + (slot - barWidth) / 2, barTop, barWidth, Math.max(2, Math.abs(zeroY - y(value))));
    });
    context.textAlign = "center";
    context.fillText(`${revealCount} of ${values.length} eligible sessions revealed`, left + chartWidth / 2, height - 8);
    const output = document.querySelector('[data-readout="hrr60"]');
    if (output) {
        const latest = shown[shown.length - 1];
        output.textContent = `${revealCount} of ${values.length} measured session differences shown${latest ? ` · ${latest.participant_id}/${latest.session_id}: ${latest.hrr60_bpm} bpm` : ""}`;
    }
}

function draw(state) {
    if (state.kind === "recovery") drawRecovery(state);
    else drawHrr60(state);
}

function tick(now) {
    let playing = false;
    for (const state of states.values()) {
        if (!state.playing) continue;
        playing = true;
        if (state.lastFrame !== null) {
            const elapsed = Math.min((now - state.lastFrame) / 1000, 0.1) * state.speed;
            state.progress += state.kind === "recovery" ? elapsed * 3 : elapsed * 1.5;
            if (state.progress >= state.end) {
                state.progress = state.end;
                state.playing = false;
            }
        }
        state.lastFrame = now;
        draw(state);
    }
    if (playing) frameHandle = window.requestAnimationFrame(tick);
    else frameHandle = null;
}

document.querySelectorAll("canvas[data-animation]").forEach((canvas) => {
    const kind = canvas.dataset.animation;
    const state = {
        canvas,
        kind,
        playing: false,
        progress: 0,
        end: kind === "recovery"
            ? 60
            : animationData.sessions.filter((item) => item.hrr60_bpm !== null).length,
        speed: 1,
        lastFrame: null,
    };
    states.set(kind, state);
    draw(state);
});

document.querySelectorAll("[data-action]").forEach((button) => {
    button.addEventListener("click", () => {
        const state = states.get(button.dataset.target);
        if (!state) return;
        if (button.dataset.action === "play") {
            if (state.progress >= state.end) state.progress = 0;
            state.playing = true;
            state.lastFrame = null;
            if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
                state.progress = state.end;
                state.playing = false;
                draw(state);
            } else if (frameHandle === null) {
                frameHandle = window.requestAnimationFrame(tick);
            }
        } else if (button.dataset.action === "pause") {
            state.playing = false;
            state.lastFrame = null;
        } else {
            state.playing = false;
            state.progress = 0;
            state.lastFrame = null;
        }
        draw(state);
    });
});

document.querySelectorAll('[data-control="speed"]').forEach((control) => {
    control.addEventListener("input", () => {
        const state = states.get(control.dataset.target);
        if (state) state.speed = Number(control.value);
    });
});
