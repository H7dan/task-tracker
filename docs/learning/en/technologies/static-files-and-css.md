# Static Files and the Theme

**Static files** are files sent to the browser unchanged: CSS, JavaScript, images. Unlike templates, Django does not render them.

## Where they live

[config/settings.py](../../../../config/settings.py):

```python
STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
```

- `STATIC_URL` is the URL prefix: `static/css/site.css` is served at `/static/css/site.css`.
- `STATICFILES_DIRS` lists project-wide folders, like `DIRS` for templates. The stylesheet is [static/css/site.css](../../../../static/css/site.css). An app can also have its own `<app>/static/` folder; Django finds both.

In a template:

```django
{% load static %}
<link rel="stylesheet" href="{% static 'css/site.css' %}">
```

`{% load static %}` enables the tag, and `{% static %}` builds the URL from `STATIC_URL`. Never write `/static/...` by hand: in production the prefix may change, for example to a CDN address.

## Who serves them

- In development, `runserver` serves static files itself while `DEBUG=True`; the `django.contrib.staticfiles` app does this.
- In production Django does not serve them. `manage.py collectstatic` copies every static file into one folder, and the web server or a package such as WhiteNoise sends them. This is set up in Phase 3.

If the browser shows an old style after a CSS change, reload the page without the cache: `Ctrl+F5`.

## CSS custom properties

The palette is defined once as **custom properties** (CSS variables) and used everywhere:

```css
:root { --bg: #F5ECD7; --accent: #C8963E; }
body { background: var(--bg); }
button[type="submit"] { background: var(--accent); }
```

`:root` is the `<html>` element, so its variables are visible on the whole page. Changing a color means changing one line.

## Light and dark theme

The dark palette redefines only the variables, so every rule that uses `var(--bg)` changes by itself:

```css
:root[data-theme="dark"] { color-scheme: dark; --bg: #262624; --accent: #B5654A; }
```

`data-theme` on `<html>` is set by [static/js/theme.js](../../../../static/js/theme.js):

1. It reads the saved choice from `localStorage` under the key `theme` (`"light"` or `"dark"`). **localStorage** is a small key-value store the browser keeps per site; it survives reloads and restarts.
2. When nothing is saved, it asks the system theme with `matchMedia("(prefers-color-scheme: dark)")`.
3. The toggle button in the navigation swaps `light` and `dark` and saves the choice. The page does not reload: changing the attribute switches the variables at once.

The script is loaded in `<head>` **without** `defer`, so it runs before the browser paints the page. A script at the end of the page would run after the first paint, and every page would flash in the light theme first.

Without JavaScript the attribute is never set and the light theme is used. `color-scheme` tells the browser to draw its own controls, such as checkboxes and scrollbars, in the matching theme.

The button's icons are inline SVG on a 24×24 grid. They use `fill="currentColor"`, so they take the button's text color (`--on-accent`). The moon is a circle with a second, shifted circle cut out through an SVG `mask`: white parts of a mask keep the shape, black parts remove it. CSS shows the sun in the light theme and the moon in the dark one.

## The 60/30/10 rule

A design rule of thumb for color proportions:

| Share | Role | Here |
|---|---|---|
| 60% | Dominant color | Page background `--bg` |
| 30% | Secondary color | Surfaces `--surface` (navigation buttons, fields, table headers, banner) and text |
| 10% | Accent | `--accent`: main actions (`.button.primary`), the theme toggle, field underlines, the banner mark |

The accent draws the eye only while it is rare. That is why every button is quiet by default and only the main action of a page or dialog gets the class `primary`. A rule like "every submit button is accented" would make Log out, Close project, and Save look equally important.

## Contrast

Text must stay readable: WCAG, the web accessibility standard, asks for a contrast ratio of at least 4.5:1 for normal text. The light accent `#C8963E` on the light background gives only about 2.3:1, so links do not use it directly. They use a mix of the accent and the text color:

```css
--link: color-mix(in srgb, var(--accent) 45%, var(--text));
```

This gives about 5:1 in the light theme and 7.7:1 in the dark one. Browsers show contrast in their developer tools: right-click an element, choose "Inspect", and look at the color picker of `color`.

## Modal dialogs

A **modal dialog** is a window over the page that blocks the page until it is closed. HTML has a built-in element for it:

```html
<dialog id="dialog-assign">
  <div class="dialog-body"> …form… </div>
</dialog>
```

- `dialog.showModal()` opens it, puts it on top of everything, and darkens the page behind it. The dark layer is styled with the `::backdrop` pseudo-element.
- Escape closes it without any code; `dialog.close()` closes it from a script.
- A click on the dark backdrop is reported as a click **on the `<dialog>` element itself**. The project gives `<dialog>` no padding and puts the padding on the inner `.dialog-body`, so any click inside the content has a different target. [static/js/dialogs.js](../../../../static/js/dialogs.js) closes the dialog when `event.target === dialog`.

A button opens its dialog through a data attribute, `data-dialog="dialog-assign"`, so the script needs no list of dialogs. The form inside still posts to a normal URL, which also works as a separate page when JavaScript is off.

## A dialog that works without a script

The error dialog of [templates/base.html](../../../../templates/base.html) must show its message even when JavaScript is off. Two built-in features make that possible:

- The `open` attribute shows a `<dialog>` without a script, but **not modal**: no backdrop, the page stays usable. The rule `.error-dialog:not(:modal) { position: static; }` puts such a dialog into the page flow, so it reads as a block of text at the top. The `:modal` pseudo-class matches only a dialog opened with `showModal()`.
- A form with `method="dialog"` closes its dialog when submitted, without a request to the server and without a script. The OK button is its submit button.

[static/js/dialogs.js](../../../../static/js/dialogs.js) then calls `close()` and `showModal()`, so with JavaScript the same dialog opens modal over the page.

## Loading a page into a dialog

The member card is a normal page. [static/js/member-card.js](../../../../static/js/member-card.js) shows it in a dialog instead of leaving the current page:

```js
const response = await fetch(link.href);
const page = new DOMParser().parseFromString(await response.text(), "text/html");
dialog.querySelector("[data-card]").replaceChildren(page.querySelector(".member-card"));
dialog.showModal();
```

- `fetch(url)` downloads a page in the background. The browser sends the session cookie for the same site, so Django sees the signed-in user and checks access as usual.
- `DOMParser` turns the HTML text into a document without showing it, so the script can pick one block with `querySelector`.
- `replaceChildren()` puts that block into the dialog in place of the previous card.

One click listener on `document` handles every name link, including links added later; this is called **event delegation**. `event.preventDefault()` stops the normal navigation. When `fetch` fails, the script falls back to `location.href = link.href`, and Ctrl+click is left alone so it still opens a new tab. Without JavaScript the link is a normal link. Building the page first and improving it with a script is called **progressive enhancement**.

## Status badges

A task status is a small rounded label, a **badge**, rendered by [tasks/_status.html](../../../../tasks/templates/tasks/_status.html):

```django
<span class="status status-{{ status }}">{{ label }}</span>
```

The status code becomes part of the class name (`status-rework`), so the CSS colors statuses without any logic in the template. Eight statuses fall into four groups that share a color: draft, development, testing, and completed. Fewer colors are easier to remember than eight. Colors are mixed from the palette with `color-mix()`, so the badges follow the theme by themselves.

Text inside a small badge often looks lower than the middle. A font keeps empty space above capital letters for accents (`É`), and that space is part of the line box. The new CSS property `text-box` cuts it off:

```css
text-box: trim-both cap alphabetic;
```

The box then runs from the top of the capitals (`cap`) to the baseline (`alphabetic`), and equal padding puts the text in the middle. A browser that does not know the property ignores it and shows the badge as before. Ignoring unknown properties is how CSS stays compatible, so new features can be added without breaking old browsers.

## Narrow screens

A **media query** applies rules only when a condition is true, for example a narrow window:

```css
@media (max-width: 40rem) {
  table { display: block; overflow-x: auto; }
}
```

The `<meta name="viewport" content="width=device-width">` tag in `base.html` makes a phone report its real width; without it, the phone would pretend to be a 980-pixel desktop and shrink the page. On a narrow screen the header wraps, project tabs scroll sideways, and a wide table scrolls inside itself instead of the whole page. To try it, open the developer tools (F12) and switch on the device toolbar (Ctrl+Shift+M).

## A countdown before confirming

[static/js/countdown.js](../../../../static/js/countdown.js) keeps a confirmation button disabled for a few seconds:

```js
button.dataset.label ??= button.textContent;   // remember "Remove" once
button.disabled = true;
button.textContent = `${button.dataset.label} (${left})`;
```

`setInterval(tick, 1000)` calls `tick` every second until the time is up; `clearInterval` stops it. The timer is stored on the button, so reopening the dialog stops the old timer before starting a new one. `??=` assigns only when the left side is empty, so the original label survives every restart.

The shared question dialog of [confirm.js](../../../../static/js/confirm.js) takes the delay from the form's `data-confirm-delay`; the removal and leave dialogs mark their button with `data-countdown`. This is only a pause for the user: the server checks every action as before and never waits.

## Two columns with grid

The task page puts its fields and description side by side (step 2.5):

```css
.task-overview {
  display: grid;
  grid-template-columns: minmax(0, 20rem) minmax(0, 1fr);
}
```

`display: grid` splits the block into columns, and each child takes one. `1fr` is one share of the free space; `minmax(0, ...)` lets a column shrink below the width of its longest word, which `overflow-wrap: anywhere` then breaks. Inside the narrow-screen media query the template becomes one column, so the blocks stack.

## A panel that opens without a script

```html
<details class="history">
  <summary>Status history (3)</summary>
  ...
</details>
```

The browser shows only the `<summary>` with a marker until it is clicked; the `open` attribute would start it opened. The keyboard and screen readers work with it out of the box.

## Hidden but reachable

`.visually-hidden` hides an element from the screen but keeps it for screen readers and the keyboard, unlike `display: none` or the `hidden` attribute, which remove it completely. The comment label and the file input use it.

Which of two rules wins is decided by specificity, the weight of a selector: ids, then classes and attributes, then element names. `form div > input:not([type="checkbox"])` has one attribute and three elements, so it beats a lone class and would give the hidden input back its full width. A utility class like this one uses `!important`, which wins over normal rules.

A related trap: `display: flex` in a class overrides the `hidden` attribute, so the chip list has `.file-chips[hidden] { display: none; }`.

## A text area that grows

```js
body.style.height = "auto";
body.style.height = body.scrollHeight + "px";
```

`scrollHeight` is the height of all the text, also the part that does not fit. Resetting to `auto` first lets the area shrink when text is deleted. CSS caps it with `max-height: 60vh`, then the text scrolls. The CSS property `field-sizing: content` does the same without a script, but not every browser supports it yet.

## Loading scripts

Every page loads scripts the same way, in the `<head>` of [templates/base.html](../../../../templates/base.html):

```django
<script src="{% static 'js/theme.js' %}"></script>
<script src="{% static 'js/countdown.js' %}" defer></script>
<script src="{% static 'js/dialogs.js' %}" defer></script>
…
{% block scripts %}{% endblock %}
```

- A plain `<script>` stops the parsing of the page until it has run, and it sees only the elements above it. That is what `theme.js` needs: the theme is set before the first paint ([Light and dark theme](#light-and-dark-theme)).
- `defer` downloads the script while the page is parsed and runs it once the whole page is parsed, just before `DOMContentLoaded`. Deferred scripts run **in document order**, so `countdown.js` defines `startCountdown` before `dialogs.js` uses it, and a page's own scripts from `{% block scripts %}` run after the shared ones.
- Shared dialog behavior lives in one script, [static/js/dialogs.js](../../../../static/js/dialogs.js): one click listener on `document` opens a dialog for a button with `data-dialog`, closes any dialog on a `data-close` button or the backdrop, and reopens the error dialog as a modal. Thanks to [event delegation](#loading-a-page-into-a-dialog), it serves every page and every dialog without knowing them.

No template has code inside `<script>…</script>` or in attributes such as `onclick="…"`; every script is a file in `static/js/`. A **Content-Security-Policy** (CSP) is a response header that tells the browser which scripts it may run. With every script in a file, a strict policy such as `script-src 'self'` can forbid inline code, which is where an XSS attack would put its own. A test, [config/test_templates.py](../../../../config/test_templates.py), checks this rule and `defer` in every template.

A script that needs a value from its tag reads it from a data attribute: `document.currentScript` is the `<script>` element running now, also for deferred scripts, so [task-filter.js](../../../../static/js/task-filter.js) reads `document.currentScript.dataset.project`.

## Further reading

- https://developer.mozilla.org/en-US/docs/Web/HTML/Element/script#defer
- https://developer.mozilla.org/en-US/docs/Web/HTTP/CSP
- https://docs.djangoproject.com/en/6.1/howto/static-files/
- https://developer.mozilla.org/en-US/docs/Web/CSS/Using_CSS_custom_properties
- https://developer.mozilla.org/en-US/docs/Web/CSS/@media/prefers-color-scheme
- https://developer.mozilla.org/en-US/docs/Web/CSS/CSS_media_queries/Using_media_queries
- https://developer.mozilla.org/en-US/docs/Web/CSS/text-box
