# Embedding `<avatar-presence>`

`<avatar-presence>` is a framework-agnostic web component. It connects to one Avatar run over SSE,
reduces messages with the same reducer as the app, and renders inside its own Shadow DOM. It is
read-only: there are no approve/reject/answer controls or outbound messages.

## Quick start (same origin)

Pages served by Avatar (for example `http://127.0.0.1:8790/embed`) can use the component directly:

```html
<script type="module" src="http://127.0.0.1:8790/avatar-widget.js"></script>
<avatar-presence run-id="fixture-release-check" mode="corner" skin="orbit"></avatar-presence>
```

The component's server origin comes from the script URL that loaded it (`import.meta.url`). There is
no `src` attribute and it will not connect to an arbitrary host.

## Attributes

| Attribute | Values | Default | Meaning |
|---|---|---|---|
| `run-id` | run identifier | — | Run to display. Required to connect; invalid ids show a local message and make no request. |
| `mode` | `corner` · `stage` · `inline` | `corner` | Layout: floating corner button with expandable panel, full stage card, or compact inline card. |
| `skin` | `orbit` · `mira` | `orbit` | Character art. Unknown values fall back to `orbit`. |
| `calm` | boolean attribute | off | Static poses and no reactions (also `calm="false"` to disable). |

Changing `run-id` reconnects. Changing `mode`, `skin` or `calm` updates the component in place.
`Escape` closes the corner panel and returns focus to the corner button.

## Cross-origin pages

By default only same-origin pages can read Avatar. To embed on a different origin, the Avatar
operator lists its exact origin(s) and restarts the server:

```powershell
$env:AVATAR_EMBED_ORIGINS = "http://localhost:5173,https://notes.example.test"
uv run avatar serve
```

Allowed embed origins receive read-only CORS for:

- `GET /api/runs`, `GET /api/runs/{id}`, `GET /api/runs/{id}/events/stream`
- `GET /avatar-widget.js`

They never receive CORS for mutations, deletion, export, root HTML, or WebSockets, and credentials are
never allowed. An entry with a path, wildcard, `null` or credentials is rejected at startup. Add only
origins you control: any page on a listed origin can read all local runs through those read
endpoints.

## Security behaviour

- Shadow DOM with constructed stylesheets (`adoptedStyleSheets`); no inline `<style>`, no `innerHTML`
  with dynamic data, no `postMessage` listener.
- All agent text is set via `textContent`; the static skin SVG is parsed with `DOMParser` and
  imported as nodes.
- No external requests: only the Avatar server origin derived from the script URL.
- If the browser lacks constructable stylesheets, the component is unstyled but still read-only; it
  does not fall back to inline styles that would violate CSP.
- Voice is not part of the embed component in v0.1.

## JavaScript API

Importing `avatar-widget.js` registers the element (if not already defined) and exports
`AvatarPresenceElement` and `registerAvatarPresence()`. The element type can be used directly:

```js
const widget = document.createElement("avatar-presence");
widget.setAttribute("run-id", "openjiuwen-live-...");
widget.setAttribute("mode", "stage");
document.querySelector("#agent-slot").append(widget);
```

For TypeScript types, see `web/src/widget/avatar-widget.ts`. For custom characters or non-browser
clients, use the lower-level [protocol](protocol.md) and Python SDK:
`from avatar.sdk import PresenceEmitter, AsyncPresenceEmitter`.
