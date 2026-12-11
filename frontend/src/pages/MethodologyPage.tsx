export function MethodologyPage() {
  return (
    <div className="mx-auto max-w-4xl px-4 py-8 sm:px-6">
      <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-xs">
        <h1 className="text-xl font-semibold text-slate-900">
          Weather Risk Classification &amp; Ranking Methodology
        </h1>
        <p className="mt-2 text-sm text-slate-600">
          Every route checkpoint is evaluated independently across wind speed, rainfall intensity, and snowfall intensity at its estimated arrival time, then adjusted for cargo weight.
        </p>

        <div className="mt-6 grid gap-6 md:grid-cols-2">
          <section className="rounded-lg border border-slate-200 p-4">
            <h2 className="text-sm font-semibold text-slate-900">Wind Speed (mph)</h2>
            <ul className="mt-2 space-y-1 text-xs text-slate-700">
              <li>Low: &lt; 25 mph</li>
              <li>Moderate: 25 to &lt; 35 mph</li>
              <li>High: 35 to &lt; 45 mph (Severe if load &gt; 40,000 lb)</li>
              <li>Severe: 45 to &lt; 55 mph (No Travel if load &gt; 30,000 lb)</li>
              <li>No Travel: &ge; 55 mph (any load)</li>
            </ul>
          </section>

          <section className="rounded-lg border border-slate-200 p-4">
            <h2 className="text-sm font-semibold text-slate-900">Precipitation Intensity (in/hr)</h2>
            <ul className="mt-2 space-y-1 text-xs text-slate-700">
              <li>Rain Low &lt; 0.10 | Mod 0.10–0.25 | High &gt; 0.25–0.50 | Severe &gt; 0.50–1.00 | No Travel &gt; 1.00</li>
              <li>Snow Low &lt; 0.5 | Mod 0.5–1.0 | High &gt; 1.0–2.0 | Severe &gt; 2.0–3.0 | No Travel &gt; 3.0</li>
            </ul>
          </section>
        </div>

        <section className="mt-6 rounded-lg border border-slate-200 p-4">
          <h2 className="text-sm font-semibold text-slate-900">Route Recommendation Priority</h2>
          <ol className="mt-2 list-decimal space-y-1 pl-4 text-xs text-slate-700">
            <li>Avoid routes with No-Travel sections when viable routes exist.</li>
            <li>Fewest Severe-risk miles.</li>
            <li>Fewest High-risk miles.</li>
            <li>Lowest distance-weighted average risk score (Low=0, Moderate=1, High=2, Severe=3, No Travel=4).</li>
            <li>Shortest estimated travel duration.</li>
          </ol>
        </section>
      </div>
    </div>
  )
}
