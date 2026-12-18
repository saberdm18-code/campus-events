(function () {
  "use strict";

  var MONTHS = [
    "فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور",
    "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند"
  ];
  var DIGITS = "۰۱۲۳۴۵۶۷۸۹";
  var MOBILE_QUERY = "(max-width: 480px)";

  function fa(value) {
    return String(value).replace(/\d/g, function (digit) {
      return DIGITS[Number(digit)];
    });
  }

  function latin(value) {
    return String(value || "").replace(/[۰-۹٠-٩]/g, function (digit) {
      var index = DIGITS.indexOf(digit);
      return index < 0 ? "٠١٢٣٤٥٦٧٨٩".indexOf(digit) : index;
    });
  }

  function isMobile() {
    return window.matchMedia(MOBILE_QUERY).matches;
  }

  function decoratePicker(picker) {
    if (!picker.hasAttribute("role")) {
      picker.setAttribute("role", "dialog");
      picker.setAttribute("aria-label", "انتخاب تاریخ شمسی");
    }

    var strongs = picker.querySelectorAll(".jalali-suite-datepicker__header strong");
    var year = strongs[0] ? parseInt(latin(strongs[0].textContent), 10) : NaN;
    var monthName = strongs[1] ? strongs[1].textContent.trim() : "";

    picker.querySelectorAll("button[data-day]").forEach(function (button) {
      var day = parseInt(latin(button.getAttribute("data-day")), 10);
      var label = monthName;
      if (!isNaN(day)) {
        label = fa(day) + " " + monthName;
        if (!isNaN(year)) {
          label += " " + fa(year);
        }
      }
      button.setAttribute("aria-label", label);

      var selected = button.classList.contains("is-selected");
      button.setAttribute("aria-pressed", selected ? "true" : "false");

      if (button.classList.contains("is-today")) {
        button.setAttribute("aria-current", "date");
      } else {
        button.removeAttribute("aria-current");
      }
    });

    picker.querySelectorAll("button[data-month], button[data-year]").forEach(function (button) {
      if (!button.getAttribute("aria-label")) {
        button.setAttribute("aria-label", "تغییر ماه یا سال");
      }
    });
  }

  function positionPicker(picker, input) {
    if (!input || picker.hidden) {
      return;
    }

    if (isMobile()) {
      picker.style.position = "";
      picker.style.left = "";
      picker.style.top = "";
      picker.style.right = "";
      picker.style.bottom = "";
      return;
    }

    var margin = 8;
    var viewportWidth = document.documentElement.clientWidth;
    var viewportHeight = window.innerHeight;
    var rect = input.getBoundingClientRect();

    picker.style.position = "fixed";
    picker.style.right = "auto";
    picker.style.bottom = "auto";
    picker.style.left = "0px";
    picker.style.top = "0px";

    var pickerWidth = picker.offsetWidth || 300;
    var pickerHeight = picker.offsetHeight || 300;

    var left = rect.left;
    if (left + pickerWidth > viewportWidth - margin) {
      left = viewportWidth - margin - pickerWidth;
    }
    if (left < margin) {
      left = margin;
    }

    var gap = 6;
    var top = rect.bottom + gap;
    var spaceBelow = viewportHeight - rect.bottom - gap - margin;
    var spaceAbove = rect.top - gap - margin;

    if (pickerHeight > spaceBelow && spaceAbove > spaceBelow) {
      top = rect.top - gap - pickerHeight;
    }
    if (top < margin) {
      top = margin;
    }
    if (top + pickerHeight > viewportHeight - margin) {
      top = Math.max(margin, viewportHeight - margin - pickerHeight);
    }

    picker.style.left = Math.round(left) + "px";
    picker.style.top = Math.round(top) + "px";
  }

  function focusDay(picker, day) {
    var button = picker.querySelector('button[data-day="' + day + '"]');
    if (button) {
      button.focus();
    }
    return button;
  }

  function enhancePicker(input, picker) {
    var rafId = 0;
    var openedAt = 0;

    function schedulePosition() {
      if (rafId) {
        return;
      }
      rafId = window.requestAnimationFrame(function () {
        rafId = 0;
        if (!picker.hidden) {
          positionPicker(picker, input);
        }
      });
    }

    function refresh() {
      if (picker.hidden) {
        return;
      }
      decoratePicker(picker);
      schedulePosition();
    }

    new MutationObserver(function () {
      if (!picker.hidden) {
        openedAt = Date.now();
      }
      refresh();
    }).observe(picker, { attributes: true, attributeFilter: ["hidden"] });

    // On small screens the picker is centered over the field. The click that
    // opens it can end on the picker instead of the input, so ignore that one
    // stray click instead of letting it close the picker immediately.
    document.addEventListener("click", function (event) {
      if (
        isMobile() &&
        !picker.hidden &&
        openedAt &&
        Date.now() - openedAt < 400 &&
        event.target !== input &&
        !picker.contains(event.target)
      ) {
        openedAt = 0;
        event.stopPropagation();
        event.preventDefault();
      }
    }, true);

    new MutationObserver(function () {
      refresh();
    }).observe(picker, { childList: true, subtree: true });

    picker.addEventListener("click", function () {
      refresh();
    });

    window.addEventListener("resize", schedulePosition);
    window.addEventListener("scroll", schedulePosition, true);

    input.addEventListener("keydown", function (event) {
      if (event.key === "ArrowDown" && !picker.hidden && event.target === input) {
        var defaultButton =
          picker.querySelector("button[data-day].is-selected") ||
          picker.querySelector("button[data-day].is-today") ||
          picker.querySelector("button[data-day]");
        if (defaultButton) {
          event.preventDefault();
          defaultButton.focus();
        }
      }
    });

    picker.addEventListener("keydown", function (event) {
      var target = event.target.closest ? event.target.closest("button[data-day]") : null;
      if (!target) {
        return;
      }

      var currentDay = parseInt(latin(target.getAttribute("data-day")), 10);
      var buttons = picker.querySelectorAll("button[data-day]");
      var lastDay = buttons.length;
      var delta = 0;
      var nextDay = currentDay;

      if (event.key === "Escape") {
        event.preventDefault();
        picker.hidden = true;
        input.focus();
        return;
      }

      if (event.key === "ArrowLeft") {
        delta = 1;
      } else if (event.key === "ArrowRight") {
        delta = -1;
      } else if (event.key === "ArrowUp") {
        delta = -7;
      } else if (event.key === "ArrowDown") {
        delta = 7;
      } else if (event.key === "Home") {
        nextDay = 1;
      } else if (event.key === "End") {
        nextDay = lastDay;
      } else if (event.key === "PageUp" || event.key === "PageDown") {
        event.preventDefault();
        var step = event.key === "PageUp" ? -1 : 1;
        var monthButton = picker.querySelector('button[data-month="' + step + '"]');
        if (monthButton) {
          monthButton.click();
          var newCount = picker.querySelectorAll("button[data-day]").length;
          focusDay(picker, Math.min(currentDay, newCount));
        }
        return;
      } else {
        return;
      }

      event.preventDefault();

      if (delta !== 0) {
        nextDay = currentDay + delta;
      }

      if (nextDay >= 1 && nextDay <= lastDay) {
        focusDay(picker, nextDay);
        return;
      }

      if (delta !== 0) {
        var monthStep = nextDay < 1 ? -1 : 1;
        var navButton = picker.querySelector('button[data-month="' + monthStep + '"]');
        if (navButton) {
          navButton.click();
          var count = picker.querySelectorAll("button[data-day]").length;
          focusDay(picker, nextDay < 1 ? count : 1);
        }
      }
    });
  }

  function enhancePickers() {
    var inputs = document.querySelectorAll("input[data-jalali-datepicker]");
    var pickers = document.querySelectorAll(".jalali-suite-datepicker");
    if (!inputs.length || inputs.length !== pickers.length) {
      return;
    }
    inputs.forEach(function (input, index) {
      enhancePicker(input, pickers[index]);
    });
  }

  function enhanceFormFields() {
    var counter = 0;

    document.querySelectorAll(".form-field").forEach(function (field) {
      var errorList = field.querySelector(".errorlist");
      var help = field.querySelector(".helptext, .form-field__hint");
      var describedBy = [];

      if (errorList) {
        if (!errorList.id) {
          counter += 1;
          errorList.id = "field-errors-" + counter;
        }
        describedBy.push(errorList.id);
      }

      if (help) {
        if (!help.id) {
          counter += 1;
          help.id = "field-help-" + counter;
        }
        describedBy.push(help.id);
      }

      var controls = field.querySelectorAll("input, select, textarea");
      controls.forEach(function (control) {
        if (control.type === "hidden") {
          return;
        }
        if (field.classList.contains("form-field--error")) {
          control.setAttribute("aria-invalid", "true");
        }
        if (describedBy.length) {
          var existing = control.getAttribute("aria-describedby");
          var ids = existing ? existing.split(/\s+/) : [];
          describedBy.forEach(function (id) {
            if (ids.indexOf(id) === -1) {
              ids.push(id);
            }
          });
          control.setAttribute("aria-describedby", ids.join(" "));
        }
      });
    });
  }

  function enhanceSubmittingForms() {
    var selector = "form.auth-form, form.organizer-form, form.registration-actions, form.filter-form";

    function resetForm(form) {
      delete form.dataset.submitting;
      form.querySelectorAll('button[type="submit"]').forEach(function (button) {
        button.disabled = false;
        button.classList.remove("is-loading");
        button.removeAttribute("aria-busy");
      });
    }

    document.querySelectorAll(selector).forEach(function (form) {
      form.addEventListener("submit", function (event) {
        if (form.dataset.submitting === "true") {
          event.preventDefault();
          return;
        }
        form.dataset.submitting = "true";
        form.querySelectorAll('button[type="submit"]').forEach(function (button) {
          button.classList.add("is-loading");
          button.setAttribute("aria-busy", "true");
          window.setTimeout(function () {
            if (form.dataset.submitting === "true") {
              button.disabled = true;
            }
          }, 0);
        });
      });

      window.addEventListener("pageshow", function () {
        resetForm(form);
      });
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    enhancePickers();
    enhanceFormFields();
    enhanceSubmittingForms();
  });
}());
