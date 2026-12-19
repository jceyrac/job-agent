// Applies the saved appearance (spec 055) before the first paint. Mirrors src/lib/appearance.ts
// (a test pins the key, values and result). Classic, synchronous, same origin.
/* global window, document */
(function () {
  var mode = "system";
  try {
    var v = window.localStorage.getItem("job_agent.appearance");
    if (v === "light" || v === "dark") mode = v;
  } catch {
    mode = "system"; // storage blocked: System
  }
  if (mode === "system") return; // the attribute is absent and the metas keep their media colours
  document.documentElement.setAttribute("data-theme", mode);
  var metas = document.querySelectorAll('meta[name="theme-color"]');
  var colour = null, i, m;
  for (i = 0; i < metas.length; i++) {
    m = metas[i];
    if (m.getAttribute("data-default") == null) m.setAttribute("data-default", m.getAttribute("content") || "");
    if ((m.getAttribute("media") || "").indexOf(mode) !== -1) colour = m.getAttribute("data-default");
  }
  if (colour == null) return;
  for (i = 0; i < metas.length; i++) metas[i].setAttribute("content", colour);
})();
