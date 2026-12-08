(function () {
  function init() {
    var article = document.querySelector(".md-content article");
    if (!article) return;
    if (article.querySelectorAll("details").length < 2) return;
    var bar = document.createElement("div");
    bar.className = "expand-all-bar";
    var btn = document.createElement("button");
    btn.type = "button";
    btn.className = "expand-all-btn";
    btn.textContent = "Expand all";
    bar.appendChild(btn);
    article.insertBefore(bar, article.firstChild);
    btn.addEventListener("click", function () {
      var all = article.querySelectorAll("details");
      var anyClosed = Array.prototype.some.call(all, function (d) { return !d.open; });
      Array.prototype.forEach.call(all, function (d) { d.open = anyClosed; });
      btn.textContent = anyClosed ? "Collapse all" : "Expand all";
    });
    window.addEventListener("beforeprint", function () {
      Array.prototype.forEach.call(article.querySelectorAll("details"), function (d) {
        d.setAttribute("data-prev-open", d.open ? "1" : "0");
        d.open = true;
      });
    });
    window.addEventListener("afterprint", function () {
      Array.prototype.forEach.call(article.querySelectorAll("details[data-prev-open]"), function (d) {
        d.open = d.getAttribute("data-prev-open") === "1";
        d.removeAttribute("data-prev-open");
      });
    });
  }
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
