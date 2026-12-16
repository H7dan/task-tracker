# Browser Storage

How the application keeps small interface preferences in the browser. The rule of what may go there, and the full list of keys and cookies, is in [Browser storage](../../../architecture.md#browser-storage).

## Three places in the browser

| Place | Lives until | Sent to the server | Used for |
|---|---|---|---|
| `localStorage` | The user clears it | Never | The theme, the last task list filter of each project |
| `sessionStorage` | The browser tab closes | Never | An unsent transition comment (step 1.10) |
| Cookies | Their expiry | With every request | The session, the CSRF secret, one-time messages |

`localStorage` and `sessionStorage` are key-value stores per site: both keys and values are strings. Only JavaScript on the page reads them. Cookies travel to the server with every request, which is why Django uses them for the session.

Any script on the page can read `localStorage`, so it never holds tokens, passwords, or personal data. The session cookie is `HttpOnly`: scripts cannot read it at all.

## The server never trusts it

The user can open the browser's developer tools and change any stored value. So the browser keeps only what changes how a page **looks**. [task-filter.js](../../../../static/js/task-filter.js) turns the stored filter into an ordinary URL parameter, the same one a click on a tab produces. The view checks `?filter=` against a fixed list and falls back to `my` for anything else, so a forged value can at most open the default tab.

## The task filter script

```js
const key = "taskFilter:" + document.currentScript.dataset.project;
```

- One key per project (`taskFilter:5`), because each project's list remembers its own tab.
- `document.currentScript` is the `<script>` element that is running now. The template puts the project ID into its `data-project` attribute, and `dataset.project` reads it. The script needs no global variables.

```js
if (params.has("filter")) { localStorage.setItem(key, params.get("filter")); return; }
const saved = localStorage.getItem(key);
if (saved && saved !== "my") { params.set("filter", saved); location.replace("?" + params); }
```

- A URL **with** `filter` saves it, so clicking a tab is enough to remember it.
- A URL **without** it opens the saved tab. `location.replace()` loads the new URL **instead of** the current one in the history, so the Back button does not return to the unfiltered URL, which would redirect again.
- `my` is the server default, so it needs no second load.

Every storage call is in `try … catch`: some private browsing modes and strict settings block storage and throw an error. The page then still works, it just does not remember the tab.

## Further reading

- https://developer.mozilla.org/en-US/docs/Web/API/Window/localStorage
- https://developer.mozilla.org/en-US/docs/Web/API/Document/currentScript
- https://developer.mozilla.org/en-US/docs/Web/API/Location/replace
