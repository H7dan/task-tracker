// Keeps a confirmation button disabled for a few seconds and shows the time left, so a
// hard-to-undo action is not confirmed by a reflex click. Used by confirm.js and dialogs.js.
// Only a pause for the user: the server does not wait, and every action is checked there.
function startCountdown(button, seconds) {
  clearInterval(button.countdownTimer); // the dialog may be reopened before the timer ends
  button.dataset.label ??= button.textContent;
  let left = seconds;

  function tick() {
    if (left > 0) {
      button.disabled = true;
      button.textContent = `${button.dataset.label} (${left})`;
      left -= 1;
    } else {
      clearInterval(button.countdownTimer);
      button.disabled = false;
      button.textContent = button.dataset.label;
    }
  }

  tick();
  button.countdownTimer = setInterval(tick, 1000);
}
