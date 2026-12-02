# API and lifecycle

## Options

| `ClientOptions` argument | Default | Meaning |
| --- | --- | --- |
| `token` | required | Authentication token |
| `api_base_url` | `https://rpc-api.hieuxyz.workers.dev` | Image service |
| `always_reconnect` | `False` | Also reconnect after normal close 1000 |
| `properties` | Windows / Discord Client / hieuxyz©rpc | Identify properties |
| `connection_timeout` | `30000` milliseconds | Each attempt through READY/RESUMED |
| `gateway_url` | `wss://gateway.discord.gg/` | Gateway endpoint |
| `reconnect_delay` | `5.0` seconds | Initial retry delay |
| `max_reconnect_delay` | `60.0` seconds | Retry-delay cap |

The client can be constructed before `asyncio.run()`. Call and await `run()` in the
event loop that will own it. One supervisor performs connection attempts and
retries. Readiness is preserved across failed attempts; connection failures do
not leave a permanent reconnect lock. The retry delay doubles up to its cap and
resets after a ready session. `run()` raises on a terminal initial gateway error.

Missing heartbeat ACKs and transport failures trigger reconnect. READY/RESUMED
replay the latest cached presence, including updates made during an outage.
Sequence zero is resumable. Codes 4007/4009 and non-resumable INVALID_SESSION
discard session state. Invalid sessions wait a randomized 1–5 seconds. Codes
4004, 4010–4014 stop retries regardless of `always_reconnect`.

Use `try/finally: await client.close(True)` for deterministic shutdown. This stops
gateway/heartbeat/renewal tasks and closes the pooled image HTTP session. `close`
returns a task, preserving the old fire-and-forget call style, but callers should
await it before stopping the loop. Treat a force-closed client as terminal.

## Builder reference

All setters return `self`. `create_rpc()` and `remove_rpc(instance)` manage
multiple builders; building any one sends the aggregate and the last builder's
status. `ActivityType` and `ActivityFlags` are exported from `hieuxyz_rpc`.

| Methods | Purpose |
| --- | --- |
| `set_name`, `set_details`, `set_state` | Text, limited to 128 Unicode code points |
| `set_type` | Integer/enum or case-insensitive playing, streaming, listening, watching, custom, competing |
| `set_timestamps(start=None, end=None)` | Unix milliseconds; omitted values are not serialized |
| `set_party(current_size, max_size, id_val='hieuxyz')` | Party ID and sizes |
| `set_large_image(source, text=None)`, `set_small_image(...)` | Image and hover text; omitting text removes the old caption |
| `set_buttons(list)`, `add_button(label, url)` | Two buttons maximum; labels limited to 32 code points |
| `set_application_id` | 17–20 ASCII digits |
| `set_status` | online, idle, dnd, invisible, offline |
| `set_platform` | desktop, android, ios, samsung, xbox, ps4, ps5, embedded |
| `set_flags`, `set_sync_id`, `set_secrets`, `set_instance` | Advanced activity fields |
| `await build_activity()` | Resolve activity without sending; returns `None` when empty |
| `await build()`, `await update_rpc()` | Resolve aggregate and queue presence; no server delivery ACK exists |
| `large_image_url`, `small_image_url`, `current_status` | Read-only properties |

Clearers: `clear_details`, `clear_state`, `clear_timestamps`, `clear_party`,
`clear_buttons`, `clear_secrets`, `clear_instance`, `clear_large_image`,
`clear_small_image`. `clear()` resets activity/images/app/platform and schedules an
update, retaining status and cache. `clear_cache()` frees resolved assets,
application assets and renewal metadata. `stop_background_renewal()` stops checks;
`destroy()` additionally clears state/cache. False/zero fields are preserved.

## Images

`DiscordImage(key)`, `ExternalImage(url)`, `LocalImage(path, file_name=None)`,
`RawImage(key)` and `ApplicationImage(name)` are exported. Strings automatically
detect CDN URLs, Discord paths, application asset names and raw keys. Use
`LocalImage` explicitly for files. Signed CDN query parameters are preserved;
lookalike hostnames are not trusted. Upload file names distinguish cache entries.

Caches are bounded to 50 entries, with message IDs evicted together with assets.
Uploaded signed attachments can renew within one hour of expiry, on reuse and in
ten-minute background checks. Failed application lookup is retried on a later
build. Images resolve before a payload is sent; failed images are omitted.

`ImageService(api_base_url=None, discord_api_base_url='https://discord.com/api/v10')`
supports custom service endpoints. HTTP sessions are reused, requests have
30-second deadlines, and file handles are scoped to uploads. If used independently
of `Client`, close it with `await service.close()`.

## Package builds and types

The package includes a `py.typed` marker and public type exports for IDE completion
and static checks. `PresenceStatus`, `DiscordPlatform`, `ActivityButton`,
`ActivitySecrets` and `UploadResult` describe supported values and payload shapes.
Wheel builds run mypy in strict mode and fail on type errors before packaging.
Mypy and aiohttp are declared build dependencies so this also works in isolated
build environments. Values obtained from the network still require runtime checks.
