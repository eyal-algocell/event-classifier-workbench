// Chart tooltips for the HTML report (spec §11.1): any element with data-tip shows its
// text next to the pointer. Inlined into the report; no network, no libraries.
(function () {
  var tip = document.getElementById("tooltip");
  if (!tip) return;
  document.addEventListener("mouseover", function (e) {
    var el = e.target && e.target.closest ? e.target.closest("[data-tip]") : null;
    if (!el) return;
    tip.textContent = el.getAttribute("data-tip");
    tip.style.display = "block";
  });
  document.addEventListener("mousemove", function (e) {
    tip.style.left = e.clientX + 12 + "px";
    tip.style.top = e.clientY + 12 + "px";
  });
  document.addEventListener("mouseout", function (e) {
    var el = e.target && e.target.closest ? e.target.closest("[data-tip]") : null;
    if (el) tip.style.display = "none";
  });
})();
