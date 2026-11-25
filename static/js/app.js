// LabDrop frontend interactions

document.addEventListener("DOMContentLoaded", function () {
  /* ------------------------------------------------------------------ */
  /* Responsive sidebar                                                  */
  /* ------------------------------------------------------------------ */
  var sidebar = document.getElementById("sidebar");
  var overlay = document.getElementById("sidebarOverlay");
  var toggle = document.getElementById("sidebarToggle");

  function openSidebar() {
    if (!sidebar) return;
    sidebar.classList.add("open");
    if (overlay) overlay.classList.add("show");
  }

  function closeSidebar() {
    if (!sidebar) return;
    sidebar.classList.remove("open");
    if (overlay) overlay.classList.remove("show");
  }

  if (toggle) {
    toggle.addEventListener("click", function (e) {
      e.stopPropagation();
      if (sidebar && sidebar.classList.contains("open")) {
        closeSidebar();
      } else {
        openSidebar();
      }
    });
  }

  if (overlay) {
    overlay.addEventListener("click", closeSidebar);
  }

  document.addEventListener("click", function (e) {
    if (!sidebar) return;
    if (sidebar.classList.contains("open")) {
      if (!sidebar.contains(e.target) && e.target !== toggle) {
        closeSidebar();
      }
    }
  });

  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape") closeSidebar();
  });

  /* ------------------------------------------------------------------ */
  /* Login / Register                                                    */
  /* ------------------------------------------------------------------ */
  var roleTabs = Array.prototype.slice.call(
    document.querySelectorAll("[data-auth-tab]")
  );
  var rolePanels = Array.prototype.slice.call(
    document.querySelectorAll("[data-auth-panel]")
  );
  var roleInput = document.getElementById("login-role");
  var roleTabsWrap = document.querySelector(".role-tabs");

  function activateRole(role) {
    roleTabs.forEach(function (tab) {
      var active = tab.getAttribute("data-auth-tab") === role;
      tab.classList.toggle("active", active);
      tab.setAttribute("aria-selected", active ? "true" : "false");
    });

    rolePanels.forEach(function (panel) {
      var active = panel.getAttribute("data-auth-panel") === role;
      panel.classList.toggle("active", active);

      // Disabled controls are skipped by browser validation, which keeps
      // hidden role panels from blocking the visible form.
      panel.querySelectorAll("input, select, textarea").forEach(function (field) {
        if (field.type === "hidden") return;
        field.disabled = !active;
      });
    });

    if (roleInput) roleInput.value = role;
  }

  if (roleTabs.length) {
    roleTabs.forEach(function (tab) {
      tab.addEventListener("click", function () {
        activateRole(tab.getAttribute("data-auth-tab"));
      });
    });

    var initialTab = roleTabs.filter(function (tab) {
      return tab.classList.contains("active");
    })[0];
    activateRole(initialTab ? initialTab.getAttribute("data-auth-tab") : "student");
  }

  var modeButtons = Array.prototype.slice.call(
    document.querySelectorAll("[data-auth-mode]")
  );
  var modePanels = Array.prototype.slice.call(
    document.querySelectorAll("[data-auth-mode-panel]")
  );
  var authTitle = document.querySelector("[data-auth-title]");
  var authSubtitle = document.querySelector("[data-auth-subtitle]");

  function setAuthMode(mode) {
    modeButtons.forEach(function (button) {
      button.classList.toggle(
        "active",
        button.getAttribute("data-auth-mode") === mode
      );
    });

    modePanels.forEach(function (panel) {
      panel.hidden = panel.getAttribute("data-auth-mode-panel") !== mode;
    });

    document.querySelectorAll(".auth-login-only").forEach(function (element) {
      element.hidden = mode !== "login";
    });

    if (roleTabsWrap) roleTabsWrap.hidden = mode !== "login";
    if (authTitle) {
      authTitle.textContent =
        authTitle.getAttribute("data-" + mode + "-text") || authTitle.textContent;
    }
    if (authSubtitle) {
      authSubtitle.textContent =
        authSubtitle.getAttribute("data-" + mode + "-text") ||
        authSubtitle.textContent;
    }
  }

  if (modeButtons.length) {
    modeButtons.forEach(function (button) {
      button.addEventListener("click", function () {
        setAuthMode(button.getAttribute("data-auth-mode") || "login");
      });
    });

    document.querySelectorAll("[data-auth-switch]").forEach(function (button) {
      button.addEventListener("click", function () {
        setAuthMode(button.getAttribute("data-auth-switch") || "login");
      });
    });

    setAuthMode(window.location.hash === "#register" ? "register" : "login");
  }

  /* ------------------------------------------------------------------ */
  /* Upload dropzone                                                     */
  /* ------------------------------------------------------------------ */
  document.querySelectorAll("[data-file-dropzone]").forEach(function (zone) {
    var input = zone.querySelector("[data-file-input]");
    if (!input) return;

    var fileName = zone.querySelector("[data-file-name]");
    var defaultLabel = fileName ? fileName.textContent : "Drag & drop your files here";

    function showFiles() {
      if (!fileName) return;
      if (input.files && input.files.length) {
        var label =
          input.files.length === 1
            ? input.files[0].name
            : input.files.length + " files selected";
        fileName.textContent = label;
        zone.classList.add("has-file");
      } else {
        fileName.textContent = defaultLabel;
        zone.classList.remove("has-file");
      }
    }

    input.addEventListener("change", showFiles);

    ["dragenter", "dragover"].forEach(function (eventName) {
      zone.addEventListener(eventName, function (e) {
        e.preventDefault();
        zone.classList.add("drag-over");
      });
    });

    ["dragleave", "drop"].forEach(function (eventName) {
      zone.addEventListener(eventName, function (e) {
        e.preventDefault();
        zone.classList.remove("drag-over");
      });
    });

    zone.addEventListener("drop", function (e) {
      if (!e.dataTransfer || !e.dataTransfer.files.length) return;
      try {
        input.files = e.dataTransfer.files;
        showFiles();
      } catch (error) {
        // Older browsers do not allow assigning FileList directly.
      }
    });
  });

  /* ------------------------------------------------------------------ */
  /* Lightweight list filtering                                          */
  /* ------------------------------------------------------------------ */
  document.querySelectorAll("[data-filter]").forEach(function (search) {
    var selector = search.getAttribute("data-filter");
    var target = selector ? document.querySelector(selector) : null;
    if (!target) return;

    var items = Array.prototype.slice.call(
      target.querySelectorAll("[data-filter-item]")
    );

    search.addEventListener("input", function () {
      var query = search.value.trim().toLowerCase();

      items.forEach(function (item) {
        var match =
          query === "" || item.textContent.toLowerCase().indexOf(query) !== -1;
        item.hidden = !match;
      });
    });
  });

  /* ------------------------------------------------------------------ */
  /* Admin announcement audience toggle                                  */
  /* ------------------------------------------------------------------ */
  var target = document.getElementById("announcement-target");
  var list = document.getElementById("announcement-faculty-list");
  if (target && list) {
    target.addEventListener("change", function () {
      list.style.display = this.value === "selected" ? "block" : "none";
    });
  }
});
