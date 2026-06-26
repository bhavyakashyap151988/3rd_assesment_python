// preview.js
// Sends a row's data to the AJAX validation endpoint and updates that
// row's status/reasons cells in place. CSRF token is sent via header
// (Django's recommended way for AJAX POSTs), not as a hidden form field.

(function () {
  "use strict";

  function getCsrfToken() {
    return window.ASSET_REVIEW_CSRF_TOKEN || "";
  }

  function recheckRow(button) {
    const data = {
      asset_code: button.dataset.asset_code,
      day_no: button.dataset.day_no,
      asset_type: button.dataset.asset_type,
      filename: button.dataset.filename,
    };

    fetch(window.ASSET_REVIEW_AJAX_URL, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-CSRFToken": getCsrfToken(),
        "X-Requested-With": "XMLHttpRequest",
      },
      body: JSON.stringify(data),
    })
      .then(function (response) {
        return response.json();
      })
      .then(function (result) {
        const row = button.closest("tr");
        const statusCell = row.querySelector(".live-status");
        const reasonsCell = row.querySelector(".live-reasons");

        statusCell.textContent = result.status;
        statusCell.className = "live-status status-" + result.status;
        reasonsCell.textContent = (result.reasons || []).join("; ");
      })
      .catch(function (err) {
        console.error("Validation request failed:", err);
      });
  }

  document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll(".recheck-btn").forEach(function (btn) {
      btn.addEventListener("click", function () {
        recheckRow(btn);
      });
    });
  });
})();
