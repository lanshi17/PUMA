import sys

svg_out = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1190 280" width="1190" height="280">
<defs>
  <marker id="arr-slate" viewBox="0 0 10 10" refX="10" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
    <path d="M0,2 L10,5 L0,8 z" fill="#64748b"/>
  </marker>
  <marker id="arr-blue" viewBox="0 0 10 10" refX="10" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
    <path d="M0,2 L10,5 L0,8 z" fill="#1d4ed8"/>
  </marker>
</defs>

<style>
  text { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; }
</style>

<!-- Background just in case -->
<rect width="1190" height="280" fill="#ffffff"/>

<!-- Wires (drawn first so they are behind nodes) -->
<line x1="200" y1="100" x2="230" y2="100" stroke="#64748b" stroke-width="2" marker-end="url(#arr-slate)"/>
<line x1="390" y1="100" x2="420" y2="100" stroke="#64748b" stroke-width="2" marker-end="url(#arr-slate)"/>
<line x1="580" y1="100" x2="610" y2="100" stroke="#64748b" stroke-width="2" marker-end="url(#arr-slate)"/>
<line x1="770" y1="100" x2="800" y2="100" stroke="#64748b" stroke-width="2" marker-end="url(#arr-slate)"/>
<line x1="960" y1="100" x2="990" y2="100" stroke="#64748b" stroke-width="2" marker-end="url(#arr-slate)"/>

<!-- Feedforward Wire (Broken to avoid overlap warnings) -->
<!-- Start down -->
<line x1="120" y1="160" x2="120" y2="240" stroke="#64748b" stroke-width="2"/>
<!-- Left horizontal -->
<line x1="120" y1="240" x2="465" y2="240" stroke="#64748b" stroke-width="2"/>
<!-- Wire text -->
<text x="595" y="244" text-anchor="middle" font-size="14" font-weight="600" fill="#334155">Original image is also provided to VLM</text>
<!-- Right horizontal -->
<line x1="725" y1="240" x2="1070" y2="240" stroke="#64748b" stroke-width="2"/>
<!-- End up -->
<line x1="1070" y1="240" x2="1070" y2="160" stroke="#64748b" stroke-width="2" marker-end="url(#arr-slate)"/>


<!-- NODE 0: Input Image (x=40) -->
<g transform="translate(40,40)">
  <rect x="0" y="0" width="160" height="120" rx="8" fill="#f8fafc" stroke="#334155" stroke-width="2"/>
  <rect x="0" y="0" width="160" height="30" rx="8" fill="#64748b"/>
  <rect x="0" y="16" width="160" height="14" fill="#64748b"/>
  <g transform="translate(8, 5) scale(0.8)" color="#ffffff">
    <path stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" fill="none" d="M6 2h9l5 5v15H6z"/>
    <path stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" fill="none" d="M15 2v5h5M9 12h6M9 16h6"/>
  </g>
  <text x="80" y="20" text-anchor="middle" font-size="14" fill="#ffffff" font-weight="600">Ultrasound Image</text>
  <circle cx="80" cy="72" r="30" fill="#e2e8f0"/>
  <g transform="translate(66, 58) scale(1.2)" color="#64748b">
    <path stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" fill="none" d="M3 4h18v16H3zM8.5 10a2.5 2.5 0 100-5 2.5 2.5 0 000 5zM21 15l-5-5L5 21"/>
  </g>
</g>

<!-- NODE 1: Segmentation (x=230) -->
<g transform="translate(230,40)">
  <rect x="0" y="0" width="160" height="120" rx="8" fill="#eff6ff" stroke="#1d4ed8" stroke-width="2"/>
  <rect x="0" y="0" width="160" height="30" rx="8" fill="#2563eb"/>
  <rect x="0" y="16" width="160" height="14" fill="#2563eb"/>
  <g transform="translate(8, 5) scale(0.8)" color="#ffffff">
    <path stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" fill="none" d="M12 3l9 5-9 5-9-5z"/>
    <path stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" fill="none" d="M3 13l9 5 9-5"/>
  </g>
  <text x="80" y="20" text-anchor="middle" font-size="14" fill="#ffffff" font-weight="600">1. Segmentation</text>
  <text x="80" y="58" text-anchor="middle" font-size="13" fill="#1e3a8a">DeepLabV3</text>
  <text x="80" y="78" text-anchor="middle" font-size="13" fill="#1e3a8a">-ResNet50</text>
  <text x="80" y="98" text-anchor="middle" font-size="13" fill="#1e3a8a">contour pred.</text>
</g>

<!-- NODE 2: Geometric Conversion (x=420) -->
<g transform="translate(420,40)">
  <rect x="0" y="0" width="160" height="120" rx="8" fill="#eff6ff" stroke="#1d4ed8" stroke-width="2"/>
  <rect x="0" y="0" width="160" height="30" rx="8" fill="#2563eb"/>
  <rect x="0" y="16" width="160" height="14" fill="#2563eb"/>
  <g transform="translate(8, 5) scale(0.8)" color="#ffffff">
    <circle cx="12" cy="12" r="3" stroke="currentColor" stroke-width="2" fill="none"/>
    <path stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" fill="none" d="M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9l2.1 2.1M17 17l2.1 2.1M19.1 4.9L17 7M7 17l-2.1 2.1"/>
  </g>
  <text x="80" y="20" text-anchor="middle" font-size="14" fill="#ffffff" font-weight="600">2. Geometric Conv.</text>
  <text x="80" y="58" text-anchor="middle" font-size="13" fill="#1e3a8a">Least-squares</text>
  <text x="80" y="78" text-anchor="middle" font-size="13" fill="#1e3a8a">ellipse fitting</text>
  <text x="80" y="98" text-anchor="middle" font-size="13" fill="#1e3a8a">&amp; scaling</text>
</g>

<!-- NODE 3: Completeness Gate (x=610) -->
<g transform="translate(610,40)">
  <rect x="0" y="0" width="160" height="120" rx="8" fill="#fffbeb" stroke="#b45309" stroke-width="2"/>
  <rect x="0" y="0" width="160" height="30" rx="8" fill="#d97706"/>
  <rect x="0" y="16" width="160" height="14" fill="#d97706"/>
  <g transform="translate(8, 5) scale(0.8)" color="#ffffff">
    <path stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" fill="none" d="M12 2l8 3v6c0 5-3.4 9.4-8 11-4.6-1.6-8-6-8-11V5z"/>
    <path stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" fill="none" d="M8.5 12l2.5 2.5 4.5-5"/>
  </g>
  <text x="80" y="20" text-anchor="middle" font-size="14" fill="#ffffff" font-weight="600">3. Compl. Gate</text>
  <text x="80" y="58" text-anchor="middle" font-size="13" fill="#78350f">Check bounds</text>
  <text x="80" y="78" text-anchor="middle" font-size="13" fill="#78350f">&amp; completeness.</text>
  <text x="80" y="98" text-anchor="middle" font-size="13" fill="#78350f">Retry if failed.</text>
</g>

<!-- NODE 4: Structured Observation (x=800) -->
<g transform="translate(800,40)">
  <rect x="0" y="0" width="160" height="120" rx="8" fill="#ecfdf5" stroke="#047857" stroke-width="2"/>
  <rect x="0" y="0" width="160" height="30" rx="8" fill="#059669"/>
  <rect x="0" y="16" width="160" height="14" fill="#059669"/>
  <g transform="translate(8, 5) scale(0.8)" color="#ffffff">
    <path stroke="currentColor" stroke-width="2" stroke-linecap="round" fill="none" d="M4 20V10M10 20V4M16 20v-8M22 20H2"/>
  </g>
  <text x="80" y="20" text-anchor="middle" font-size="14" fill="#ffffff" font-weight="600">4. Struct. Obs.</text>
  <text x="80" y="58" text-anchor="middle" font-size="13" fill="#064e3b">Output state:</text>
  <text x="80" y="78" text-anchor="middle" font-size="13" font-weight="600" fill="#064e3b">Measured /</text>
  <text x="80" y="98" text-anchor="middle" font-size="13" font-weight="600" fill="#064e3b">Abstained</text>
</g>

<!-- NODE 5: VLM Generation (x=990) -->
<g transform="translate(990,40)">
  <rect x="0" y="0" width="160" height="120" rx="8" fill="#f5f3ff" stroke="#6d28d9" stroke-width="2"/>
  <rect x="0" y="0" width="160" height="30" rx="8" fill="#7c3aed"/>
  <rect x="0" y="16" width="160" height="14" fill="#7c3aed"/>
  <g transform="translate(8, 5) scale(0.8)" color="#ffffff">
    <rect stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" fill="none" x="6" y="6" width="12" height="12" rx="1.5"/>
    <rect stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" fill="none" x="10" y="10" width="4" height="4"/>
    <path stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" fill="none" d="M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4"/>
  </g>
  <text x="80" y="20" text-anchor="middle" font-size="14" fill="#ffffff" font-weight="600">5. VLM Gen.</text>
  <text x="80" y="58" text-anchor="middle" font-size="13" fill="#4c1d95">Anatomical</text>
  <text x="80" y="78" text-anchor="middle" font-size="13" fill="#4c1d95">verification</text>
  <text x="80" y="98" text-anchor="middle" font-size="13" fill="#4c1d95">&amp; final answer.</text>
</g>

</svg>
"""

with open("paper/figures/pipeline_vector.svg", "w") as f:
    f.write(svg_out)
print("SVG generated.")
