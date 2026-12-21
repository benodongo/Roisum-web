"use strict";

(() => {
    const reportForm = document.querySelector("[data-report-form]");
    if (reportForm) {
        const type = reportForm.querySelector("#id_report_type");
        const category = reportForm.querySelector("#id_report_sub_type");
        const filterCategories = () => {
            for (const option of category.options) {
                const available = !option.value || option.dataset.reportType === type.value;
                option.hidden = !available;
                option.disabled = !available;
            }
        };
        filterCategories();
        type.addEventListener("change", () => {
            filterCategories();
            if (category.selectedOptions[0]?.disabled) category.value = "";
        });
    }

    const dataElement = document.querySelector("#road-report-data");
    if (!dataElement) return;
    const points = JSON.parse(dataElement.textContent);
    const group = document.querySelector("#coordinate-points");
    const placeholder = document.querySelector("#coordinate-placeholder");
    const details = document.querySelector("#point-detail");
    const reset = document.querySelector("[data-clear-selection]");
    const streetMap = document.querySelector("#street-map");
    const streetMapLink = document.querySelector("#street-map-link");
    const streetMapStatus = document.querySelector("#street-map-status");
    const validPoints = points.filter(point =>
        Number.isFinite(point.latitude) && Math.abs(point.latitude) <= 90 &&
        Number.isFinite(point.longitude) && Math.abs(point.longitude) <= 180
    );
    const streetPoints = validPoints.filter(point => Math.abs(point.latitude) < 85.05);
    const markerStyle = {radius: 8, color: "#fff", weight: 2, fillColor: "#b65b35", fillOpacity: 1};
    const markers = new Map();
    let map;
    let initialBounds;
    let tileError = false;
    let selectedId = null;

    function setMapStatus(message) {
        const coverage = validPoints.length > streetPoints.length
            ? " Polar reports are available in the coordinate overview only." : "";
        streetMapStatus.textContent = message + coverage + (tileError
            ? " Some street tiles could not be loaded. Check your connection; report coordinates remain available." : "");
    }

    function setLargerMapLink(latitude, longitude, zoom) {
        const url = new URL("https://www.openstreetmap.org/");
        url.searchParams.set("mlat", latitude);
        url.searchParams.set("mlon", longitude);
        url.hash = `map=${zoom}/${latitude}/${longitude}`;
        streetMapLink.href = url.href;
    }

    if (typeof L === "undefined") {
        streetMap.hidden = true;
        setMapStatus("The street map library could not be loaded. Use the coordinate overview or larger-map link.");
    } else {
        map = L.map(streetMap, {minZoom: 2, maxZoom: 19, scrollWheelZoom: false})
            .setView([-1.27263, 36.80551], 13);
        map.attributionControl.setPrefix(false);
        L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
            maxZoom: 19,
            keepBuffer: 2,
            attribution: '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap contributors</a>',
        }).on("tileerror", () => {
            tileError = true;
            setMapStatus("Street-map imagery is partially unavailable.");
        }).addTo(map);
        for (const point of streetPoints) {
            const tooltip = document.createElement("span");
            tooltip.textContent = point.description;
            const marker = L.circleMarker([point.latitude, point.longitude], markerStyle)
                .addTo(map).bindTooltip(tooltip).on("click", () => selectPoint(point, true));
            const element = marker.getElement();
            element.setAttribute("tabindex", "0");
            element.setAttribute("role", "button");
            element.setAttribute("aria-label", point.description);
            element.addEventListener("keydown", event => {
                if (event.key === "Enter" || event.key === " ") {
                    event.preventDefault();
                    selectPoint(point, true);
                }
            });
            markers.set(point.id, marker);
        }
        if (streetPoints.length) {
            initialBounds = L.latLngBounds(streetPoints.map(point => [point.latitude, point.longitude]));
            map.fitBounds(initialBounds, {padding: [30, 30], maxZoom: 15, animate: false});
            const center = map.getCenter();
            setLargerMapLink(center.lat, center.lng, map.getZoom());
        }
        setMapStatus("Select a report or marker for details. Community observations are not verified navigation instructions.");
    }
    const initialMapLink = streetMapLink.href;
    document.dispatchEvent(new CustomEvent("roisum:map-ready", {detail: {map}}));
    if (validPoints.length !== points.length) {
        details.textContent = "Some saved reports have invalid coordinates and cannot be plotted. Their details remain in the report list.";
    }
    if (!validPoints.length) {
        placeholder.textContent = points.length ? "No valid coordinates to display." : "No matching reports to display.";
        return;
    }
    placeholder.remove();
    reset.hidden = false;
    const longitudes = validPoints.map(point => point.longitude);
    const latitudes = validPoints.map(point => point.latitude);
    const minLongitude = Math.min(...longitudes);
    const maxLongitude = Math.max(...longitudes);
    const minLatitude = Math.min(...latitudes);
    const maxLatitude = Math.max(...latitudes);
    const centerLongitude = (minLongitude + maxLongitude) / 2;
    const centerLatitude = (minLatitude + maxLatitude) / 2;
    // Keep an equal angular scale and a minimum extent so one location stays centered.
    const scale = Math.min(660 / Math.max(maxLongitude - minLongitude, 0.01),
        380 / Math.max(maxLatitude - minLatitude, 0.01));
    const namespace = "http://www.w3.org/2000/svg";

    function selectPoint(point, scroll) {
        selectedId = point.id;
        const polar = Math.abs(point.latitude) >= 85.05;
        if (map) {
            streetMap.hidden = polar;
            streetMapLink.hidden = polar;
            for (const [id, marker] of markers) {
                marker.setStyle({...markerStyle, radius: id === selectedId ? 12 : 8,
                    fillColor: id === selectedId ? "#173d31" : markerStyle.fillColor});
            }
            if (!polar) {
                map.invalidateSize();
                map.setView([point.latitude, point.longitude], 15);
                markers.get(point.id).openTooltip();
                setLargerMapLink(point.latitude, point.longitude, 15);
            }
            setMapStatus(polar
                ? "Street tiles do not cover this polar latitude. Use the coordinate overview and report details."
                : `Street location: ${point.description}. For reported observations only, not verified directions.`);
        }
        group.querySelectorAll("circle").forEach(circle =>
            circle.classList.toggle("selected", circle.dataset.id === String(selectedId)));
        document.querySelectorAll(".explorer-card").forEach(card =>
            card.classList.toggle("selected", card.id === `report-${selectedId}`));
        details.replaceChildren();
        const title = document.createElement("strong");
        title.textContent = point.description;
        const location = document.createElement("div");
        location.textContent = `${point.type} | ${point.latitude.toFixed(5)}, ${point.longitude.toFixed(5)}`;
        const date = document.createElement("div");
        date.textContent = `Reported: ${new Date(point.date).toLocaleString(undefined, {timeZone: "UTC"})} UTC`;
        details.append(title, location, date);
        if (point.url) {
            const link = document.createElement("a");
            link.href = point.url;
            link.className = "text-link";
            link.textContent = "Edit your report \u2192";
            details.append(link);
        }
        if (scroll) document.querySelector(`#report-${point.id}`).scrollIntoView({block: "nearest"});
    }

    for (const point of validPoints) {
        const circle = document.createElementNS(namespace, "circle");
        circle.setAttribute("cx", String(400 + (point.longitude - centerLongitude) * scale));
        circle.setAttribute("cy", String(260 - (point.latitude - centerLatitude) * scale));
        circle.setAttribute("r", "9");
        circle.setAttribute("fill", "#28845a");
        circle.setAttribute("stroke", "#fff");
        circle.setAttribute("stroke-width", "3");
        circle.setAttribute("tabindex", "0");
        circle.setAttribute("role", "button");
        circle.setAttribute("aria-label", `${point.description}, ${point.latitude}, ${point.longitude}`);
        circle.setAttribute("class", "coordinate-point");
        circle.dataset.id = String(point.id);
        circle.addEventListener("click", () => selectPoint(point, true));
        circle.addEventListener("keydown", event => {
            if (event.key === "Enter" || event.key === " ") {
                event.preventDefault();
                selectPoint(point, true);
            }
        });
        group.append(circle);
        const button = document.querySelector(`[data-select-point="${point.id}"]`);
        button.hidden = false;
        button.addEventListener("click", () => selectPoint(point, false));
    }
    reset.addEventListener("click", () => {
        selectedId = null;
        group.querySelectorAll("circle").forEach(circle => circle.classList.remove("selected"));
        document.querySelectorAll(".explorer-card").forEach(card => card.classList.remove("selected"));
        details.textContent = "Select a report from the list to inspect its location.";
        if (map) {
            streetMap.hidden = false;
            streetMapLink.hidden = false;
            map.invalidateSize();
            for (const marker of markers.values()) marker.setStyle(markerStyle).closeTooltip();
            if (initialBounds) map.fitBounds(initialBounds, {padding: [30, 30], maxZoom: 15, animate: false});
            setMapStatus("Select a report or marker for details. Community observations are not verified navigation instructions.");
        }
        streetMapLink.href = initialMapLink;
    });
})();
