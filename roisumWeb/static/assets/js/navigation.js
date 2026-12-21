"use strict";

document.addEventListener("roisum:map-ready", event => {
    const form = document.querySelector("#route-form");
    if (!form) return;
    const map = event.detail.map;
    const status = document.querySelector("#navigation-status");
    const instruction = document.querySelector("#navigation-instruction");
    const banner = document.querySelector("#hazard-alert");
    const choices = document.querySelector("#route-choices");
    const startButton = document.querySelector("#start-driver-alerts");
    const stopButton = document.querySelector("#stop-driver-alerts");
    const planButton = document.querySelector("#plan-routes");
    const voice = document.querySelector("#route-voice");
    const preference = document.querySelector("#route-preference");
    const csrf = form.querySelector("[name=csrfmiddlewaretoken]").value;
    const warned = new Set();
    let plan, selected, picking, lastFix, watch, timer, lastInstruction;
    let layers = [];
    let active = false;
    let planning = false;
    let checking = false;
    let generation = 0;
    let progress = 0;
    let lastReplan = 0;
    let lastHazardSpeech = 0;

    async function post(url, body) {
        const response = await fetch(url, {
            method: "POST", credentials: "same-origin",
            headers: {"Content-Type": "application/json", "X-CSRFToken": csrf, "Accept": "application/json"},
            body: JSON.stringify(body), signal: AbortSignal.timeout(25000),
        });
        const data = await response.json();
        if (!response.ok) {
            const error = new Error(typeof data.detail === "string" ? data.detail
                : Object.entries(data).map(([field, messages]) => `${field}: ${[].concat(messages).join(" ")}`).join("; "));
            error.status = response.status;
            throw error;
        }
        return data;
    }

    function point(prefix) {
        return {
            latitude: Number(document.querySelector(`#${prefix}-latitude`).value),
            longitude: Number(document.querySelector(`#${prefix}-longitude`).value),
        };
    }

    function setPoint(prefix, latitude, longitude) {
        clearPlan();
        document.querySelector(`#${prefix}-latitude`).value = latitude.toFixed(6);
        document.querySelector(`#${prefix}-longitude`).value = longitude.toFixed(6);
    }

    function clearPlan() {
        generation++;
        plan = selected = undefined;
        choices.replaceChildren();
        for (const layer of layers) layer.remove();
        layers = [];
        controls();
    }

    function movedMetres(a, b) {
        const radians = Math.PI / 180;
        const value = Math.sin((a.latitude - b.latitude) * radians / 2) ** 2 +
            Math.cos(a.latitude * radians) * Math.cos(b.latitude * radians) *
            Math.sin((a.longitude - b.longitude) * radians / 2) ** 2;
        return 12742000 * Math.asin(Math.sqrt(Math.min(1, value)));
    }

    function speak(text) {
        if (!voice.checked) return;
        if (!("speechSynthesis" in window)) {
            status.textContent += " Voice is unavailable; visual warnings remain active.";
            return;
        }
        window.speechSynthesis.cancel();
        const utterance = new SpeechSynthesisUtterance(text);
        utterance.onerror = error => {
            if (!["interrupted", "canceled"].includes(error.error)) {
                status.textContent = "Voice could not play. Keep visual alerts in view without interacting while driving.";
            }
        };
        window.speechSynthesis.speak(utterance);
    }

    function controls() {
        startButton.disabled = active || !selected || planning;
        stopButton.disabled = !active;
        planButton.disabled = active || planning;
        for (const input of form.querySelectorAll("input:not([type=hidden]), select, button[type=button]")) {
            input.disabled = active || planning;
        }
        for (const input of choices.querySelectorAll("input")) input.disabled = active;
    }

    function drawRoutes() {
        if (!map) return;
        for (const layer of layers) layer.remove();
        layers = plan.routes.map(route => {
            const line = L.polyline(route.geometry.coordinates.map(([lon, lat]) => [lat, lon]), {
                color: route.id === selected.id ? "#173d31" : "#7e8d9c",
                weight: route.id === selected.id ? 6 : 3, opacity: .8,
            }).addTo(map);
            line.on("click", () => { if (!active) chooseRoute(route); });
            return line;
        });
        map.fitBounds(layers[plan.routes.indexOf(selected)].getBounds(), {padding: [25, 25], maxZoom: 16});
    }

    function chooseRoute(route) {
        selected = route;
        progress = 0;
        generation++;
        lastInstruction = null;
        for (const input of choices.querySelectorAll("input")) input.checked = Number(input.value) === route.id;
        drawRoutes();
        controls();
    }

    async function planRoutes(rerouting = false) {
        if (planning) return;
        if (!rerouting && !form.reportValidity()) return;
        if (!rerouting) clearPlan();
        const requestGeneration = ++generation;
        planning = true;
        controls();
        status.textContent = rerouting ? "Off route. Updating the journey..." : "Finding route alternatives and reported issues...";
        try {
            const start = rerouting ? {latitude: lastFix.coords.latitude, longitude: lastFix.coords.longitude} : point("start");
            const result = await post("/api/navigation/routes/", {start, destination: point("destination")});
            if (requestGeneration !== generation) return;
            plan = result;
            choices.replaceChildren();
            for (const route of result.routes) {
                const label = document.createElement("label");
                label.className = "route-choice";
                const radio = document.createElement("input");
                radio.type = "radio";
                radio.name = "route";
                radio.value = route.id;
                radio.addEventListener("change", () => chooseRoute(route));
                const text = document.createElement("span");
                text.textContent = `Route ${route.id + 1}: ${Math.ceil(route.duration_s / 60)} min; ${(route.distance_m / 1000).toFixed(1)} km; ${route.report_count} reported issues`;
                label.append(radio, text);
                choices.append(label);
            }
            const ordered = [...result.routes].sort((a, b) => preference.value === "reports"
                ? a.report_count - b.report_count || a.duration_s - b.duration_s : a.duration_s - b.duration_s);
            chooseRoute(ordered[0]);
            status.textContent = rerouting ? "Route updated. Driver alerts remain active." : result.notice;
        } catch (error) {
            if (requestGeneration === generation) {
                banner.hidden = true;
                instruction.textContent = "";
                status.textContent = `Cannot plan this journey: ${error.message}`;
            }
        } finally {
            planning = false;
            controls();
        }
    }

    async function checkPosition() {
        if (!active || checking || planning || !lastFix || !selected) return;
        if (Date.now() - lastFix.timestamp > 15000) {
            banner.hidden = true;
            instruction.textContent = "";
            status.textContent = "GPS updates are stale. Road dangers cannot currently be assessed.";
            return;
        }
        checking = true;
        const requestGeneration = generation;
        const submittedFix = lastFix;
        try {
            const data = await post("/api/navigation/alerts/", {
                plan_id: plan.plan_id, route_id: selected.id, progress_m: progress,
                position: {latitude: lastFix.coords.latitude, longitude: lastFix.coords.longitude},
                accuracy_m: lastFix.coords.accuracy, speed_mps: Math.max(0, lastFix.coords.speed || 0),
            });
            if (!active || requestGeneration !== generation) return;
            if (!lastFix || Date.now() - submittedFix.timestamp > 15000 ||
                movedMetres(lastFix.coords, submittedFix.coords) > 50 ||
                (data.tracking_status === "on_route" && lastFix.coords.accuracy > 50)) {
                banner.hidden = true;
                instruction.textContent = "";
                status.textContent = "The GPS fix became stale while checking dangers. Await a new assessment.";
                return;
            }
            status.textContent = data.message;
            instruction.textContent = data.next_maneuver
                ? `In ${data.next_maneuver.distance_m} m: ${data.next_maneuver.instruction}` : "";
            banner.hidden = !data.hazards.length;
            banner.textContent = data.hazards.map(hazard => `${hazard.description} - ${hazard.distance_ahead_m} m ahead`).join(". ");
            if (["on_route", "arrived"].includes(data.tracking_status)) progress = data.progress_m;
            const fresh = data.hazards.filter(hazard => !warned.has(hazard.id)).slice(0, 3);
            if (fresh.length) {
                for (const hazard of fresh) warned.add(hazard.id);
                lastHazardSpeech = Date.now();
                speak(`Reported road danger ahead. ${fresh.map(hazard => `${hazard.description}, in ${hazard.distance_ahead_m} metres`).join(". ")}`);
            } else if (data.next_maneuver && data.next_maneuver.distance_m <= 500 &&
                data.next_maneuver.instruction !== lastInstruction && Date.now() - lastHazardSpeech > 10000) {
                lastInstruction = data.next_maneuver.instruction;
                speak(instruction.textContent);
            }
            if (data.arrived) {
                stopAlerts();
                status.textContent = data.message;
                speak("You have reached the destination area. Stop when it is safe.");
            } else if (data.tracking_status === "off_route" && Date.now() - lastReplan > 30000) {
                lastReplan = Date.now();
                await planRoutes(true);
            }
        } catch (error) {
            if (active && requestGeneration === generation) {
                banner.hidden = true;
                instruction.textContent = "";
                status.textContent = `Road dangers cannot be assessed: ${error.message}`;
                if (error.status === 401 || error.status === 403) {
                    stopAlerts();
                    status.textContent = `Driver alerts stopped: ${error.message}`;
                } else if (error.status === 404 && Date.now() - lastReplan > 30000) {
                    lastReplan = Date.now();
                    await planRoutes(true);
                }
            }
        } finally {
            checking = false;
        }
    }

    function stopAlerts() {
        active = false;
        generation++;
        if (watch !== undefined) navigator.geolocation.clearWatch(watch);
        clearInterval(timer);
        watch = undefined;
        lastFix = undefined;
        banner.hidden = true;
        instruction.textContent = "";
        if ("speechSynthesis" in window) window.speechSynthesis.cancel();
        controls();
    }

    function startAlerts() {
        if (!navigator.geolocation || !window.isSecureContext) {
            status.textContent = "GPS requires a supported browser and HTTPS (or localhost).";
            return;
        }
        active = true;
        warned.clear();
        progress = 0;
        lastHazardSpeech = 0;
        lastInstruction = null;
        generation++;
        controls();
        status.textContent = "Waiting for a fresh GPS fix. Keep your attention on the road.";
        speak("Driver alerts started. Community reports are unverified.");
        watch = navigator.geolocation.watchPosition(position => {
            lastFix = position;
            checkPosition();
        }, error => {
            banner.hidden = true;
            instruction.textContent = "";
            lastFix = undefined;
            status.textContent = `GPS is unavailable: ${error.message}. Driver warnings are not being assessed.`;
        }, {enableHighAccuracy: true, maximumAge: 0, timeout: 15000});
        timer = setInterval(checkPosition, 5000);
    }

    form.addEventListener("submit", event => { event.preventDefault(); planRoutes(); });
    for (const input of form.querySelectorAll("input[type=number]")) {
        input.addEventListener("input", () => {
            clearPlan();
            status.textContent = "Coordinates changed. Find routes again before starting alerts.";
        });
    }
    voice.addEventListener("change", () => {
        if (!voice.checked && "speechSynthesis" in window) window.speechSynthesis.cancel();
    });
    startButton.addEventListener("click", startAlerts);
    stopButton.addEventListener("click", () => { stopAlerts(); status.textContent = "Driver alerts stopped."; });
    window.addEventListener("pagehide", stopAlerts);
    for (const button of document.querySelectorAll("[data-pick-route]")) {
        button.addEventListener("click", () => {
            if (!map) { status.textContent = "The street map is unavailable. Enter coordinates manually."; return; }
            picking = button.dataset.pickRoute;
            status.textContent = `Tap the map to choose the ${picking} point.`;
        });
    }
    if (map) map.on("click", event => {
        if (!picking || active) return;
        setPoint(picking, event.latlng.lat, event.latlng.lng);
        status.textContent = `${picking} point selected.`;
        picking = undefined;
    });
    document.querySelector("#route-location").addEventListener("click", () => {
        if (!navigator.geolocation) { status.textContent = "This browser does not support location."; return; }
        navigator.geolocation.getCurrentPosition(position => {
            if (active) return;
            setPoint("start", position.coords.latitude, position.coords.longitude);
            status.textContent = "Current position selected as the start.";
        }, error => { status.textContent = `Location is unavailable: ${error.message}`; },
        {enableHighAccuracy: true, maximumAge: 0, timeout: 15000});
    });
});
