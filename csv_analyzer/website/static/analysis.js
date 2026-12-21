// The analyzer's analysis page.
// - While the file is processed, ask the server for the page's content every second and
//   show it, so column names and types appear as soon as they are known.
// - Change a column's type from its list: the server converts that column again and sends
//   the page's content back, which replaces the old one without reloading the page.
// - Filter the column list as you type, opening the folded part when needed.
// - Draw the charts (Vega-Lite specs, with vega-embed) and the map (Leaflet).
// - A choice (focus, column, comparison) asks the server again: the whole content for the
//   focus, only its card for the others. The choices live in the address (?focus=...).
(function () {
  "use strict";
  var root = document.getElementById("analysis");
  if (!root) return;
  var FINISHED = { done: true, error: true, expired: true };
  var INTERVAL = 1000;
  var refocus = null;  // a list that was disabled while its change was sent loses focus; give it back

  // ------------------------------------------------------------ replacing the content
  // What the visitor set up (open list, search, chosen statistics, focus) survives.
  function replaceBody(html, status) {
    var more = document.getElementById("columns-more");
    var search = document.getElementById("column-search");
    var focused = refocus || (document.activeElement && document.activeElement.name);
    refocus = null;
    var state = {
      moreOpen: more && more.open,
      query: search ? search.value : ""
    };
    root.innerHTML = html;
    root.setAttribute("data-status", status);
    var label = root.querySelector("[data-rows-label]");
    var crumb = document.getElementById("crumb-meta");
    if (label && crumb) crumb.textContent = label.getAttribute("data-rows-label");
    more = document.getElementById("columns-more");
    if (more && state.moreOpen) more.open = true;
    search = document.getElementById("column-search");
    if (search && state.query) search.value = state.query;
    wire();
    root.querySelectorAll(".updating").forEach(function (el) { el.classList.remove("updating"); });
    if (focused) {
      var again = root.querySelector('[name="' + CSS.escape(focused) + '"]');
      if (again) again.focus();
    }
  }

  // ------------------------------------------------------------ column search
  function wireSearch() {
    var box = document.getElementById("column-search");
    if (!box) return;
    var more = document.getElementById("columns-more");
    var none = document.getElementById("column-none");
    function filter() {
      var query = box.value.trim().toLowerCase();
      var shown = 0;
      root.querySelectorAll(".sidebar li[data-name]").forEach(function (li) {
        var match = !query || li.getAttribute("data-name").indexOf(query) !== -1;
        li.hidden = !match;
        if (match) shown++;
      });
      if (more && query) more.open = true;
      if (none) none.hidden = shown > 0;
    }
    box.addEventListener("input", filter);
    if (box.value) filter();
  }

  // ------------------------------------------------------------ charts and map
  var EMBED = {
    actions: false, renderer: "svg",
    defaultStyle: false,                       // no <style> injected: the page's CSP allows none
    tooltip: { disableDefaultStyle: true },     // the tooltip's look is in app.css instead
    // Chart expressions run by the interpreter, not compiled with new Function(): the
    // page's CSP has no 'unsafe-eval'.
    ast: true,
    expr: window.vegaInterpreter && window.vegaInterpreter.expressionInterpreter
  };
  // Numbers and dates Vega draws itself (axes, tooltips) in the page's language (i18n.vega_locale).
  var localeData = document.getElementById("vega-locale");
  if (localeData) {
    var locale = JSON.parse(localeData.textContent);
    EMBED.formatLocale = locale.format;
    EMBED.timeFormatLocale = locale.time;
  }
  var LANG = document.documentElement.lang || "en";
  var CHART_FAILED = document.documentElement.getAttribute("data-chart-failed") || "This chart could not be drawn: ";

  // Stacked charts (a histogram over its boxplot) can't take the container's width in
  // Vega-Lite, so they come with a fixed one that overflowed the narrower cards (column
  // details beside its table): give each part the width there is, down to a readable minimum.
  var STACKED_ROOM = 90;     // the y axis, its title and the padding around the plot
  var STACKED_MIN = 200;
  function fitStacked(spec, el) {
    if (!spec.vconcat || !el.clientWidth) return spec;
    var width = Math.max(STACKED_MIN, el.clientWidth - STACKED_ROOM);
    spec.vconcat.forEach(function (part) {
      if (typeof part.width === "number") part.width = width;
      (part.layer || []).forEach(function (layer) { if (typeof layer.width === "number") layer.width = width; });
    });
    return spec;
  }

  function drawCharts(scope) {
    if (!window.vegaEmbed) return;
    scope.querySelectorAll(".chart[data-spec-id]").forEach(function (el) {
      var data = document.getElementById(el.getAttribute("data-spec-id"));
      if (!data) return;
      vegaEmbed(el, fitStacked(JSON.parse(data.textContent), el), EMBED).catch(function (err) {
        el.textContent = CHART_FAILED + err.message;
      });
    });
  }

  var map = null;
  function drawMap() {
    if (map) { map.remove(); map = null; }
    var el = document.getElementById("map");
    var data = document.getElementById("map-data");
    if (!el || !data || !window.L) return;
    var cfg = JSON.parse(data.textContent);
    map = L.map(el, { preferCanvas: true, scrollWheelZoom: false, maxZoom: 18 });
    var tiles = { maxNativeZoom: cfg.nativeZoom, maxZoom: 18, subdomains: ["server", "services"] };
    L.tileLayer(cfg.tiles, Object.assign({ attribution: cfg.attribution }, tiles)).addTo(map);
    map.createPane("labels");
    map.getPane("labels").style.zIndex = 450;
    map.getPane("labels").style.pointerEvents = "none";
    L.tileLayer(cfg.labels, Object.assign({ pane: "labels" }, tiles)).addTo(map);
    var renderer = L.canvas({ padding: 0.5 }), bounds = [];
    cfg.points.forEach(function (p) {
      var m = L.circleMarker([p[0], p[1]], { renderer: renderer, radius: 3, stroke: false,
                                             fillColor: cfg.palette[p[2]], fillOpacity: 0.85 });
      if (cfg.label && p[3] !== null) {
        var tip = document.createElement("span");    // text, never HTML: names come from the file
        tip.textContent = cfg.label + ": " + p[3].toLocaleString(LANG);
        m.bindTooltip(tip);
      }
      m.addTo(map);
      bounds.push([p[0], p[1]]);
    });
    if (bounds.length) map.fitBounds(bounds, { padding: [12, 12] });
  }

  // ------------------------------------------------------------ choices
  // Each choice form is a GET form: without JavaScript it reloads the page with the new
  // address. With it, only what changes is asked for and swapped in.
  function viewQuery(form) {
    // The address holds every choice made so far; this form changes only its own.
    var params = new URLSearchParams(location.search);
    form.querySelectorAll("select, input[type=radio]:checked").forEach(function (field) {
      if (field.value) params.set(field.name, field.value); else params.delete(field.name);
    });
    return params;
  }

  function wireChoices() {
    root.querySelectorAll("form[data-view]").forEach(function (form) {
      var kind = form.getAttribute("data-view");
      form.querySelectorAll("select, input[type=radio]").forEach(function (select) {
        select.addEventListener("change", function () {
          var params = viewQuery(form);
          history.replaceState(null, "", location.pathname + "?" + params.toString());
          syncActions();
          var card = form.closest("[data-section]");
          var url = root.getAttribute("data-part") + "?" + params.toString();
          if (kind !== "focus" && kind !== "palette" && card) url += "&section=" + kind;
          var busy = (kind === "focus" || kind === "palette" || !card) ? root.querySelector(".content") : card;
          busy.classList.add("updating");
          refocus = select.name;
          fetch(url, { cache: "no-store" })
            .then(function (response) {
              if (!response.ok) throw response;
              return response.text().then(function (html) {
                if (kind !== "focus" && kind !== "palette" && card) {
                  var holder = document.createElement("div");
                  holder.innerHTML = html;
                  var fresh = holder.firstElementChild;
                  card.replaceWith(fresh);
                  drawCharts(fresh);
                  wireChoices();
                  var again = fresh.querySelector('[name="' + refocus + '"]');
                  refocus = null;
                  if (again) again.focus();
                } else {
                  replaceBody(html, response.headers.get("X-Analysis-Status") || "done");
                }
              });
            })
            .catch(function () { window.location.reload(); });
        });
      });
    });
  }

  // ------------------------------------------------------------ column types
  function sendTypes(action, data, focusName) {
    refocus = focusName;
    root.querySelectorAll(".type-select").forEach(function (s) { s.disabled = true; });
    root.classList.add("updating");
    fetch(action + location.search, { method: "POST", body: data, headers: { "X-Requested-With": "fetch" } })
      .then(function (response) {
        if (!response.ok) throw response;
        return response.text().then(function (html) {
          replaceBody(html, response.headers.get("X-Analysis-Status") || "done");
        });
      })
      .catch(function () { window.location.reload(); })  // show the page as the server has it
      .then(function () { root.classList.remove("updating"); });
  }

  function wireTypes() {
    var form = document.getElementById("types-form");
    if (!form) return;
    root.querySelectorAll(".type-select").forEach(function (select) {
      select.addEventListener("change", function () {
        var data = new FormData();
        data.append(select.name, select.value);
        sendTypes(form.action, data, select.name);
      });
    });
    // "Undo" after a change that lost values: the same request, with the previous type.
    root.querySelectorAll("form.types-undo").forEach(function (undo) {
      undo.addEventListener("submit", function (event) {
        event.preventDefault();
        var field = undo.querySelector("input[type=hidden]");
        sendTypes(undo.action, new FormData(undo), field && field.name);
      });
    });
  }

  // ------------------------------------------------------------ top bar actions
  // "Share link" and "Download report" carry the current choices, so the report matches the page.
  function syncActions() {
    document.querySelectorAll("a[data-keep-query]").forEach(function (a) {
      a.href = a.href.split("?")[0] + location.search;
    });
  }

  function wireDownload() {
    var link = document.getElementById("download-report");
    if (!link || link.getAttribute("data-wired")) return;
    link.setAttribute("data-wired", "1");
    link.addEventListener("click", function (event) {
      if (!window.fetch || !window.URL || !URL.createObjectURL) return;  // plain download instead
      event.preventDefault();
      if (link.classList.contains("busy")) return;
      var label = link.textContent;
      link.classList.add("busy");
      link.textContent = link.getAttribute("data-preparing");
      fetch(link.href, { cache: "no-store" })
        .then(function (response) {
          if (!response.ok) throw response;
          var disposition = response.headers.get("Content-Disposition") || "";
          var match = /filename\*=UTF-8''([^;]+)/.exec(disposition) || /filename="([^"]+)"/.exec(disposition);
          var name = match ? decodeURIComponent(match[1]) : "report.html";
          return response.blob().then(function (blob) {
            var url = URL.createObjectURL(blob);
            var a = document.createElement("a");
            a.href = url; a.download = name;
            document.body.appendChild(a); a.click(); a.remove();
            setTimeout(function () { URL.revokeObjectURL(url); }, 10000);
          });
        })
        .catch(function () { window.location.href = link.href; })
        .then(function () { link.classList.remove("busy"); link.textContent = label; });
    });
  }

  function wire() {
    syncActions();
    wireDownload();
    wireSearch();
    wireTypes();
    wireChoices();
    drawCharts(root);
    drawMap();
  }

  // ------------------------------------------------------------ while processing
  function poll() {
    fetch(root.getAttribute("data-part") + location.search, { headers: { "Accept": "text/html" }, cache: "no-store" })
      .then(function (response) {
        var status = response.headers.get("X-Analysis-Status") || "error";
        return response.text().then(function (html) {
          replaceBody(html, status);
          if (!FINISHED[status]) setTimeout(poll, INTERVAL);
        });
      })
      .catch(function () { setTimeout(poll, INTERVAL * 3); });  // a hiccup: try again, more slowly
  }

  wire();
  if (!FINISHED[root.getAttribute("data-status")]) setTimeout(poll, INTERVAL);
})();
