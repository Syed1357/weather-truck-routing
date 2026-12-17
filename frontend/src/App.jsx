import { useEffect, useRef, useState } from "react";
import L from "leaflet";

const API_URL =
  import.meta.env.VITE_API_URL ||
  (import.meta.env.PROD ? "" : "http://127.0.0.1:8000");
const RISK_COLORS = ["#22c55e", "#eab308", "#f97316", "#dc2626", "#581c87"];
const RISK_LABELS = ["Low", "Moderate", "High", "Severe", "No Travel"];
const ROUTE_COLORS = ["#2563eb", "#f97316", "#9333ea"];

function formatEta(iso) {
  return new Date(iso).toLocaleString([], {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

async function geocode(place) {
  const url = `https://nominatim.openstreetmap.org/search?format=json&limit=1&q=${encodeURIComponent(place)}`;
  const response = await fetch(url, { headers: { "Accept-Language": "en" } });
  if (!response.ok) throw new Error("Geocoding service unavailable");
  const data = await response.json();
  if (!data.length) throw new Error(`Could not find "${place}"`);
  return { lat: Number(data[0].lat), lng: Number(data[0].lon) };
}

export default function App() {
  const [origin, setOrigin] = useState("Chicago, IL");
  const [destination, setDestination] = useState("Denver, CO");
  const [departure, setDeparture] = useState(() => {
    const date = new Date();
    date.setMinutes(date.getMinutes() - date.getTimezoneOffset());
    return date.toISOString().slice(0, 16);
  });
  const [loadLb, setLoadLb] = useState(35000);
  const [intervalMiles, setIntervalMiles] = useState(25);
  const [result, setResult] = useState(null);
  const [selectedId, setSelectedId] = useState(null);
  const [sliderHour, setSliderHour] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const mapRef = useRef(null);
  const leafletRef = useRef(null);
  const layerRef = useRef(null);
  const fittedRef = useRef(null);
  const startedRef = useRef(false);

  useEffect(() => {
    if (!mapRef.current || leafletRef.current) return;
    const map = L.map(mapRef.current).setView([39.5, -98.35], 4);
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
    }).addTo(map);
    layerRef.current = L.layerGroup().addTo(map);
    leafletRef.current = map;
  }, []);

  useEffect(() => {
    if (!leafletRef.current || !layerRef.current) return;
    const layer = layerRef.current;
    layer.clearLayers();
    if (!result) return;

    const bounds = [];
    result.routes.forEach((route) => {
      const latLngs = route.geometry.map(([lng, lat]) => [lat, lng]);
      bounds.push(...latLngs);
      L.polyline(latLngs, {
        color: ROUTE_COLORS[route.id % ROUTE_COLORS.length],
        weight: route.id === selectedId ? 6 : 4,
        opacity: route.id === selectedId ? 0.95 : 0.55,
      })
        .addTo(layer)
        .bindTooltip(`Route ${route.id + 1}`);
    });

    const selected = result.routes.find((route) => route.id === selectedId);
    selected?.checkpoints.forEach((checkpoint) => {
      const heatScore = checkpoint.hourly_risk?.[sliderHour] ?? checkpoint.risk.score;
      L.circle([checkpoint.lat, checkpoint.lng], {
        radius: 30000,
        color: RISK_COLORS[heatScore],
        fillColor: RISK_COLORS[heatScore],
        fillOpacity: 0.25,
        weight: 0,
      }).addTo(layer);

      L.circleMarker([checkpoint.lat, checkpoint.lng], {
        radius: 6,
        color: "#ffffff",
        weight: 1,
        fillColor: RISK_COLORS[checkpoint.risk.score],
        fillOpacity: 1,
      })
        .addTo(layer)
        .bindPopup(
          `<strong>${checkpoint.distance_miles} mi</strong><br/>` +
            `ETA: ${formatEta(checkpoint.eta)}<br/>` +
            `Wind: ${checkpoint.wind_mph} mph<br/>` +
            `Rain: ${checkpoint.rain_in} in/hr<br/>` +
            `Snow: ${checkpoint.snow_in} in/hr<br/>` +
            `Risk: <strong>${checkpoint.risk.label}</strong>`
        );
    });

    if (bounds.length && fittedRef.current !== result) {
      fittedRef.current = result;
      leafletRef.current.fitBounds(bounds, { padding: [30, 30] });
    }
  }, [result, selectedId, sliderHour]);

  async function analyze(event) {
    event?.preventDefault();
    setLoading(true);
    setError("");
    try {
      const [originCoords, destinationCoords] = await Promise.all([
        geocode(origin),
        geocode(destination),
      ]);
      const response = await fetch(`${API_URL}/api/routes/`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          origin: originCoords,
          destination: destinationCoords,
          departure: new Date(departure).toISOString(),
          load_lb: Number(loadLb),
          interval_miles: Number(intervalMiles),
        }),
      });
      if (!response.ok) throw new Error("Routing service unavailable");
      const data = await response.json();
      setResult(data);
      setSelectedId(data.recommended_route_id);
      setSliderHour(0);
    } catch (err) {
      setError(err.message || "Something went wrong");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (startedRef.current) return;
    startedRef.current = true;
    analyze();
    // Run the Chicago to Denver example once on first load.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const selectedRoute = result?.routes.find((route) => route.id === selectedId);
  const sliderDate = new Date(new Date(departure).getTime() + sliderHour * 3600000);

  return (
    <div className="layout">
      <aside className="sidebar">
        <h1>Weather-Aware Truck Routing</h1>
        <p className="subtitle">
          Compare up to 3 routes by ETA weather risk, load weight and travel time.
        </p>

        <form onSubmit={analyze}>
          <label>
            Origin
            <input value={origin} onChange={(e) => setOrigin(e.target.value)} required />
          </label>
          <label>
            Destination
            <input
              value={destination}
              onChange={(e) => setDestination(e.target.value)}
              required
            />
          </label>
          <label>
            Departure
            <input
              type="datetime-local"
              value={departure}
              onChange={(e) => setDeparture(e.target.value)}
              required
            />
          </label>
          <div className="row">
            <label>
              Load (lb)
              <input
                type="number"
                min="0"
                value={loadLb}
                onChange={(e) => setLoadLb(e.target.value)}
                required
              />
            </label>
            <label>
              Checkpoint every
              <select
                value={intervalMiles}
                onChange={(e) => setIntervalMiles(e.target.value)}
              >
                <option value={10}>10 miles</option>
                <option value={25}>25 miles</option>
                <option value={50}>50 miles</option>
              </select>
            </label>
          </div>
          <button className="primary" disabled={loading}>
            {loading ? "Analyzing routes..." : "Analyze routes"}
          </button>
        </form>

        {error && <div className="error">{error}</div>}

        {result && (
          <>
            <section className="slider-box">
              <div className="slider-head">
                <strong>Forecast heatmap</strong>
                <span>
                  +{sliderHour}h · {formatEta(sliderDate.toISOString())}
                </span>
              </div>
              <input
                type="range"
                min="0"
                max="48"
                value={sliderHour}
                onChange={(e) => setSliderHour(Number(e.target.value))}
              />
              <div className="legend">
                {RISK_LABELS.map((label, index) => (
                  <span key={label}>
                    <i style={{ background: RISK_COLORS[index] }} />
                    {label}
                  </span>
                ))}
              </div>
            </section>

            <section>
              {result.routes.map((route) => (
                <button
                  key={route.id}
                  type="button"
                  className={`route-card ${route.id === selectedId ? "selected" : ""}`}
                  onClick={() => setSelectedId(route.id)}
                >
                  <span
                    className="route-dot"
                    style={{ background: ROUTE_COLORS[route.id % ROUTE_COLORS.length] }}
                  />
                  <span className="route-main">
                    <strong>
                      Route {route.id + 1}
                      {route.id === result.recommended_route_id && (
                        <em className="badge">Recommended</em>
                      )}
                    </strong>
                    <small>
                      {route.summary.distance_miles} mi · {route.summary.duration_hours} h
                      · worst {route.summary.worst_risk}
                    </small>
                    <small>
                      Severe {route.summary.severe_miles} mi · High{" "}
                      {route.summary.high_miles} mi · avg risk {route.summary.average_risk}
                    </small>
                  </span>
                </button>
              ))}
            </section>

            {selectedRoute && (
              <section>
                <h2>Checkpoints · Route {selectedRoute.id + 1}</h2>
                <div className="checkpoints">
                  {selectedRoute.checkpoints.map((checkpoint) => (
                    <div className="checkpoint" key={checkpoint.distance_miles}>
                      <span
                        className="risk-dot"
                        style={{ background: RISK_COLORS[checkpoint.risk.score] }}
                      />
                      <span>
                        <strong>{checkpoint.distance_miles} mi</strong> ·{" "}
                        {formatEta(checkpoint.eta)}
                        <small>
                          Wind {checkpoint.wind_mph} mph · Rain {checkpoint.rain_in} ·
                          Snow {checkpoint.snow_in} · {checkpoint.risk.label}
                        </small>
                      </span>
                    </div>
                  ))}
                </div>
              </section>
            )}
          </>
        )}
      </aside>
      <main ref={mapRef} className="map" />
    </div>
  );
}