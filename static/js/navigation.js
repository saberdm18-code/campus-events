(function () {
  "use strict";

  var toggle = document.querySelector(".nav-toggle");
  var navigation = document.getElementById("site-nav");
  if (!toggle || !navigation) {
    return;
  }

  var mobileQuery = window.matchMedia("(max-width: 920px)");

  function setOpen(open) {
    navigation.classList.toggle("is-open", open);
    toggle.setAttribute("aria-expanded", open ? "true" : "false");
    toggle.setAttribute("aria-label", open ? "بستن منو" : "باز کردن منو");
  }

  toggle.addEventListener("click", function () {
    setOpen(!navigation.classList.contains("is-open"));
  });

  navigation.addEventListener("click", function (event) {
    if (event.target.closest("a")) {
      setOpen(false);
    }
  });

  document.addEventListener("click", function (event) {
    if (
      navigation.classList.contains("is-open") &&
      !event.target.closest(".site-header")
    ) {
      setOpen(false);
    }
  });

  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape" && navigation.classList.contains("is-open")) {
      setOpen(false);
      toggle.focus();
    }
  });

  function handleViewportChange(event) {
    if (!event.matches) {
      setOpen(false);
    }
  }

  if (typeof mobileQuery.addEventListener === "function") {
    mobileQuery.addEventListener("change", handleViewportChange);
  } else if (typeof mobileQuery.addListener === "function") {
    mobileQuery.addListener(handleViewportChange);
  }
}());
