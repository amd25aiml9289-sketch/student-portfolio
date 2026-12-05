(function () {
  "use strict";

  // 1. Accessible mobile navigation toggle
  const navToggle = document.getElementById("nav-toggle");
  const primaryNav = document.getElementById("primary-nav");

  if (navToggle && primaryNav) {
    const closeMenu = () => {
      navToggle.setAttribute("aria-expanded", "false");
      primaryNav.classList.remove("is-open");
    };

    navToggle.addEventListener("click", () => {
      const isExpanded = navToggle.getAttribute("aria-expanded") === "true";
      navToggle.setAttribute("aria-expanded", String(!isExpanded));
      primaryNav.classList.toggle("is-open", !isExpanded);
    });

    primaryNav.querySelectorAll("a").forEach((link) => {
      link.addEventListener("click", closeMenu);
    });

    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && primaryNav.classList.contains("is-open")) {
        closeMenu();
        navToggle.focus();
      }
    });
  }

  // 2. Project category filtering
  const filterButtons = document.querySelectorAll(".filter-btn");
  const projectCards = document.querySelectorAll(".project-card");

  if (filterButtons.length && projectCards.length) {
    filterButtons.forEach((btn) => {
      btn.addEventListener("click", () => {
        const selected = btn.getAttribute("data-filter") || "all";

        filterButtons.forEach((other) => {
          const isMatch = other === btn;
          other.classList.toggle("is-active", isMatch);
          other.setAttribute("aria-pressed", String(isMatch));
        });

        projectCards.forEach((card) => {
          const category = card.getAttribute("data-category") || "";
          const show = selected === "all" || category === selected;
          card.classList.toggle("is-hidden", !show);
        });
      });
    });
  }

  // 3. Contact form validation and progressive-enhancement AJAX submission
  const contactForm = document.getElementById("contact-form");
  const statusBox = document.getElementById("contact-status");
  const submitBtn = document.getElementById("contact-submit");

  if (contactForm && statusBox && submitBtn) {
    const fieldMap = {
      name: {
        input: document.getElementById("contact-name"),
        error: document.getElementById("contact-name-error"),
      },
      email: {
        input: document.getElementById("contact-email"),
        error: document.getElementById("contact-email-error"),
      },
      inquiry_type: {
        input: document.getElementById("contact-inquiry-type"),
        error: document.getElementById("contact-inquiry-error"),
      },
      subject: {
        input: document.getElementById("contact-subject"),
        error: document.getElementById("contact-subject-error"),
      },
      message: {
        input: document.getElementById("contact-message"),
        error: document.getElementById("contact-message-error"),
      },
    };

    const setFieldError = (key, message) => {
      const entry = fieldMap[key];
      if (!entry || !entry.input || !entry.error) return;
      entry.error.textContent = message || "";
      entry.input.setAttribute("aria-invalid", message ? "true" : "false");
    };

    const clearAllErrors = () => {
      Object.keys(fieldMap).forEach((key) => setFieldError(key, ""));
      statusBox.textContent = "";
      statusBox.className = "alert is-hidden";
    };

    const showStatus = (message, kind) => {
      statusBox.textContent = message;
      statusBox.className = `alert alert-${kind === "error" ? "error" : "success"}`;
    };

    const validateClientSide = () => {
      let firstInvalid = null;
      let valid = true;

      const nameVal = (fieldMap.name.input?.value || "").trim();
      if (nameVal.length < 2 || nameVal.length > 100) {
        setFieldError("name", "Name must be between 2 and 100 characters.");
        firstInvalid = firstInvalid || fieldMap.name.input;
        valid = false;
      }

      const emailVal = (fieldMap.email.input?.value || "").trim();
      const emailOk = /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(emailVal);
      if (!emailVal || !emailOk || emailVal.length > 254) {
        setFieldError("email", "Please enter a valid email address.");
        firstInvalid = firstInvalid || fieldMap.email.input;
        valid = false;
      }

      const subjectVal = (fieldMap.subject.input?.value || "").trim();
      if (subjectVal.length < 3 || subjectVal.length > 150) {
        setFieldError("subject", "Subject must be between 3 and 150 characters.");
        firstInvalid = firstInvalid || fieldMap.subject.input;
        valid = false;
      }

      const msgVal = (fieldMap.message.input?.value || "").trim();
      if (msgVal.length < 10 || msgVal.length > 3000) {
        setFieldError("message", "Message must be between 10 and 3000 characters.");
        firstInvalid = firstInvalid || fieldMap.message.input;
        valid = false;
      }

      if (firstInvalid) {
        firstInvalid.focus();
      }
      return valid;
    };

    Object.keys(fieldMap).forEach((key) => {
      const input = fieldMap[key].input;
      if (input) {
        input.addEventListener("input", () => setFieldError(key, ""));
      }
    });

    contactForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      clearAllErrors();

      if (!validateClientSide()) {
        showStatus("Please correct the highlighted fields below.", "error");
        return;
      }

      const csrfMeta = document.querySelector('meta[name="csrf-token"]');
      const csrfToken =
        (csrfMeta && csrfMeta.getAttribute("content")) ||
        (contactForm.querySelector('input[name="csrf_token"]')?.value || "");

      const originalLabel = submitBtn.textContent;
      submitBtn.disabled = true;
      submitBtn.textContent = "Sending...";

      try {
        const formData = new FormData(contactForm);
        const response = await fetch(contactForm.action, {
          method: "POST",
          headers: {
            Accept: "application/json",
            "X-Requested-With": "fetch",
            "X-CSRFToken": csrfToken,
          },
          body: formData,
        });

        const data = await response.json().catch(() => ({}));
        if (!response.ok || !data.ok) {
          if (data.errors && typeof data.errors === "object") {
            let focused = false;
            Object.entries(data.errors).forEach(([field, msg]) => {
              setFieldError(field, String(msg));
              if (!focused && fieldMap[field]?.input) {
                fieldMap[field].input.focus();
                focused = true;
              }
            });
          }
          showStatus(
            data.message || "Unable to send your message right now. Please try again.",
            "error"
          );
          return;
        }

        contactForm.reset();
        showStatus(
          data.message || "Thanks for reaching out! Your message has been received.",
          "success"
        );
      } catch (_err) {
        showStatus("Network error while sending your message. Please try again.", "error");
      } finally {
        submitBtn.disabled = false;
        submitBtn.textContent = originalLabel;
      }
    });
  }
})();
