// Password hints on the registration page while the user types. Instant feedback only: the
// server repeats every check and adds the ones JS cannot do (similarity to the username,
// common passwords). The minimum length comes from the server through json_script.
const minLength = JSON.parse(document.getElementById("min-password-length").textContent);
const password = document.getElementById("id_password");
const confirmation = document.getElementById("id_password_confirm");
const hints = document.createElement("ul");
hints.className = "errorlist";
confirmation.parentElement.after(hints);

function check() {
  const passwordProblems = [];
  if (password.value.length < minLength) {
    passwordProblems.push(`The password must contain at least ${minLength} characters.`);
  }
  if (/^\d+$/.test(password.value)) {
    passwordProblems.push("The password cannot be entirely numeric.");
  }
  const mismatch = confirmation.value && confirmation.value !== password.value
    ? "The passwords do not match." : "";

  // A non-empty custom validity message makes the browser refuse to submit the form.
  password.setCustomValidity(passwordProblems.join(" "));
  confirmation.setCustomValidity(mismatch);

  const messages = password.value ? [...passwordProblems] : [];
  if (mismatch) messages.push(mismatch);
  hints.replaceChildren(...messages.map((text) => {
    const item = document.createElement("li");
    item.textContent = text;
    return item;
  }));
}

password.addEventListener("input", check);
confirmation.addEventListener("input", check);
check();
