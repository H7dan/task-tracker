// Modal forms: a button with data-dialog="<id>" opens <dialog id="<id>">. The dialog closes
// with Escape (built into <dialog>), its Cancel button, or a click outside its content.
// A button inside with data-countdown="5" stays disabled for 5 seconds (countdown.js).
// Loaded at the end of <body>, so the buttons already exist.
document.querySelectorAll("[data-dialog]").forEach(function (button) {
  const dialog = document.getElementById(button.dataset.dialog);
  button.addEventListener("click", function () {
    dialog.querySelectorAll("[data-countdown]").forEach(function (confirmButton) {
      startCountdown(confirmButton, Number(confirmButton.dataset.countdown));
    });
    dialog.showModal();
  });
});

document.querySelectorAll("dialog").forEach(function (dialog) {
  dialog.addEventListener("click", function (event) {
    // The content fills the dialog box, so only the backdrop reports the dialog itself.
    if (event.target === dialog || event.target.hasAttribute("data-close")) {
      dialog.close();
    }
  });
});
