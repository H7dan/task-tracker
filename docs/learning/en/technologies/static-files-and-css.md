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
- In production Django does not serve them. `manage.py collectstatic` copies every static file into one folder, and the web server or a package such as WhiteNoise sends them. This is set up in Phase 4.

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
| 10% | Accent | `--accent`: submit buttons, the theme toggle, field underlines, the banner mark |

The accent draws the eye only while it is rare. That is why navigation buttons use the surface color and only the action that submits a form gets the accent.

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

## Further reading

- https://docs.djangoproject.com/en/6.1/howto/static-files/
- https://developer.mozilla.org/en-US/docs/Web/CSS/Using_CSS_custom_properties
- https://developer.mozilla.org/en-US/docs/Web/CSS/@media/prefers-color-scheme
