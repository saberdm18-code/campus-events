(function () {
  "use strict";

  // Mobile navigation drawer for the Django Admin sidebar.
  var header = document.getElementById("header");
  var nav = document.getElementById("nav-sidebar");
  if (!header || !nav) {
    return;
  }

  var branding = document.getElementById("branding");

  var toggle = document.createElement("button");
  toggle.type = "button";
  toggle.className = "admin-nav-toggle";
  toggle.setAttribute("aria-controls", "nav-sidebar");
  toggle.setAttribute("aria-expanded", "false");
  toggle.setAttribute("aria-label", "باز کردن منوی مدیریت");
  toggle.innerHTML =
    '<span class="admin-nav-toggle__bars" aria-hidden="true"><span></span><span></span><span></span></span>' +
    '<span class="admin-nav-toggle__label">منو</span>';

  if (branding && branding.nextSibling) {
    header.insertBefore(toggle, branding.nextSibling);
  } else {
    header.insertBefore(toggle, header.firstChild);
  }

  var closeButton = document.createElement("button");
  closeButton.type = "button";
  closeButton.className = "admin-nav-close";
  closeButton.innerHTML = "<span>منوی مدیریت</span><span aria-hidden=\"true\">×</span>";
  nav.insertBefore(closeButton, nav.firstChild);

  var backdrop = document.createElement("div");
  backdrop.className = "admin-nav-backdrop";
  document.body.appendChild(backdrop);

  function setOpen(open) {
    document.body.classList.toggle("admin-nav-open", open);
    toggle.setAttribute("aria-expanded", open ? "true" : "false");
    toggle.setAttribute("aria-label", open ? "بستن منوی مدیریت" : "باز کردن منوی مدیریت");
  }

  toggle.addEventListener("click", function () {
    setOpen(!document.body.classList.contains("admin-nav-open"));
  });

  closeButton.addEventListener("click", function () {
    setOpen(false);
    toggle.focus();
  });

  backdrop.addEventListener("click", function () {
    setOpen(false);
  });

  nav.addEventListener("click", function (event) {
    if (event.target.closest("a")) {
      setOpen(false);
    }
  });

  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape" && document.body.classList.contains("admin-nav-open")) {
      setOpen(false);
      toggle.focus();
    }
  });

  var desktopQuery = window.matchMedia("(min-width: 768px)");
  if (typeof desktopQuery.addEventListener === "function") {
    desktopQuery.addEventListener("change", function (event) {
      if (event.matches) {
        setOpen(false);
      }
    });
  }
}());
