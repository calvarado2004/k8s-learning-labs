/* Point the live noVNC iframes at the desktop URL reported by the server.
 *
 * On the macOS/Lima workstation this is http://127.0.0.1:16082/vnc.html; on
 * OpenShift it is the Route published for the KubeVirt VM.  Keeping the URL
 * server-side means one UI build works on both platforms. */
(function () {
  var frames = document.querySelectorAll("[data-novnc-frame]");

  function apply(config) {
    var url = config && config.novncUrl;
    if (!url) return;
    Array.prototype.forEach.call(frames, function (frame) {
      if (frame.getAttribute("src") !== url) frame.setAttribute("src", url);
    });
  }

  fetch("/api/ui-config", { credentials: "same-origin" })
    .then(function (response) { return response.ok ? response.json() : null; })
    .then(apply)
    .catch(function () { /* leave the frame empty; the rest of the UI still works */ });
})();
