# Changelog

## English

All notable changes to this project will be documented in this file.

### [2.0.5]

#### Added

- `ImouDeviceManager.async_control_location_ptz` and `ImouHaDeviceManager.async_control_location_ptz` call the legacy `/openapi/controlLocationPTZ` endpoint to move a PTZ camera to an absolute `h`/`v` (-1 to 1) and `z` (0 to 1) position on the device's channel (channel `0` when none). Out-of-range values raise `ValueError`; sleeping cameras retry once on `21201` like other control writes (Imou-Home-Assistant #131).
- Smart-lock bindings: `audio.prompt.level` → `prompt_volume`, `audio.dnd.ringer` → `ringer_dnd`, `image.night.enabled` → `night_vision`, `detection.motion.distance` → `motion_distance`, and `battery_lock` from `power.battery.info` `type=1`. Lock `power.mode.mode` value `5` maps to `long_battery_life`.

#### Fixed

- `InvalidAppIdOrSecretException` is no longer swallowed by product-detail and AI Insight plan refreshes.
- Device paging is iterative with a page cap and stops on repeated pages; malformed rows are skipped instead of aborting discovery.
- Token responses are validated before state changes; `parse_record_flv_urls` returns the real fallback URL; PTZ only switches a channel to `ptz.aim.relative` after the fallback succeeds.
- Numeric volume ranges read and write correctly; fallback-only properties use the id the device lists and keep struct/output fields; `power.battery.info` accepts lock rows reported with `category=0`.

### [2.0.4]

#### Added

- Support v2 smart-lock capabilities (gated on `listProductDetail` `deviceType` containing `lock`): remote unlock/lock (`control.lock.open`, `control.lock.close`, `control.lock.invoke`), lock state properties (`control.lock.status`, `control.lock.state`), remote unlock enable switch (`control.lock.remote`), and push dispatch allowlist entries for all 12 `control.lock.*` events.
- Support device working/power mode select (`power.mode.mode` → `power_mode`) with normalized friendly option keys.

### [2.0.3]

#### Changed

- Publish the 2.x library under the standalone PyPI distribution and import package name **`pyimouapi2`** so it installs cleanly alongside `pyimouapi` 1.4.x (pinned by Home Assistant Core's built-in `imou` integration) without package or module collisions (#117, #121, #125).
- Log expected `device.property.get` probe responses (`DV1026`, `DV1049`) at `DEBUG` instead of `WARNING`.

#### Fixed

- Retry control writes on sleeping battery cameras when the cloud returns `21201`, including the privacy switch (`close_camera`), PTZ, and collection-point selection, after the configured wait (#119).
- PTZ direction buttons use `ptz.aim.relative` when the device lists it, so the requested duration is sent. `ptz.aim.step` remains the fallback when relative is absent (#132).
- Allow write-only color-bulb scene companion properties (`light.white.sceneData`, `light.white.sceneTransition`) without requiring them in `detail.page` capability ids.
- Refresh the cached `device.capability.list` when `capability_ids` changes while keeping prior capability scopes on transient refresh failures, merge refreshed `alarm_control_panel` metadata in `replace_capabilities`, and reject invalid FLV `record_type` values with `ValueError`.

### [2.0.2]

#### Fixed

- Color-bulb scene effects write `light.white.sceneData`, `light.white.sceneTransition`, and `light.white.level=100` with the scene id, matching the Imou Life app so the lamp actually applies static and animated scenes (#120).

### [2.0.1]

#### Fixed

- Every OpenAPI POST and snapshot download sends `Client-Type: HomeAssistant`, including when Home Assistant injects its shared `aiohttp` session. Owned-session defaults alone were not enough for traffic dashboards filtered by that header.

### [2.0.0]

#### Breaking

- **Entity registration** uses `device.detail.page` **`device.capabilityIds`** and **`channel.capabilityIds`** (with IPC channel `0` inheriting device-level ids, matching v1 placement) intersected with packaged `v2_target_map.yaml`. **`device.capability.list`** is fetched per selected device/channel only to enrich enum options, ranges, access modes, and request scopes. Legacy ability-ref and ability-name entity tables are removed.
- **`ImouHaDeviceManager.async_get_devices`** accepts `configure_device_ids` / `skip_device_ids` so unselected devices skip `device.capability.list`.
- All device control and polling paths use Open API V2 (**`device.detail.list`**, **`device.property.get/set`**, **`device.service.invoke`**, and **`device.reboot.execute`** when `system.maintenance.rebootInvoke` is in `capabilityIds`). Multi-property reads and writes split different capability scopes into separate requests.
- **`wide_dynamic`** maps to `image.wdr.mode` and is exposed as a **select** (not a bool switch); plug overcharge protection **`overcharge_switch`** is exposed as a **switch** (`control.outlet.overchargeProtection`) instead of a wattage number.

#### Added

- Package `pyimouapi.capability` — `CapabilitySet`, `applicable_capability_ids`, `async_capability_list`, `async_property_get/set`, `async_service_invoke`, `configure_imou_ha_device_from_capability`.
- `pyimouapi/data/v2_target_map.yaml` — authoritative `ha_key` → V2 `target_id` bindings for Imou Life.
- Push helpers: V2 `eventId` and `device.property.report` normalization, capability event gating helpers, push-dispatch classification, and AI tag / copywriting extraction.
- V2 color bulb (`bulb_light`), outlet countdown / overcharge / metrics, collection point, PTZ, conditional restart (`device.reboot.execute` when listed), and product-type discovery helpers.
- Cloud and local recording helpers (`cloud_record`, `local_record`, `playback.hls`, `playback.flv`) with pagination, time-bound listing, and `createDeviceRecordHls` wrapper.
- AI Insight helpers (`insight.cloud`, `insight.search`, `insight.statistics` including identified events, risk windows, and two-hour timing buckets), `getDeviceCloud` / `queryDeviceAiInsight` polling, paused cloud-plan mapping, and `insight_features_active` on `ImouHaDevice`.
- `detectDeviceSnap` (`deviceSnapDetect`) client and result parsing.
- `select_option` / `alarm_mode` friendly-key mapping for selects and the alarm panel.

#### Changed

- A collection-point read the account is not allowed to make (`OP1009`) is logged at debug and keeps the previous options.
- `select_option` maps night-vision raw `"5"` to friendly `starlight` (and back on write). Five-level `audio.volume.level` (`"1"`–`"5"`) stays numeric; the mute / low / medium / high scale is unchanged.
- Ships with Imou Life 2.0.0.

#### Fixed

- Snapshot downloads read the whole picture (truncated JPEG buffers no longer cut the frame).
- A channel whose step move is rejected with DV2116 or DV1026 uses `ptz.aim.relative` for that press and later presses until the process restarts.
- Owner cameras (`source` **bind**) use cloud HLS (`bindDeviceLive`). Shared cameras use `getStreamUrl` RTSP. Real-time FLV is not preferred (international gateways often reject it).
- When the device list says AI Insight is on, status polls call `queryDeviceAiInsight` and map `strategyStatus` onto active / paused / inactive for the AI Insight sensor.
- Transport timeouts, HTTP errors, and OpenAPI error codes are logged at warning with the endpoint. `TimeoutError` is named in the exception text (its own ``str()`` is empty).
- Local storage and device volume are read and written as device-scope properties (a channel id was leaving storage stuck at a fake `0`).
- Property polling still runs when `device.capability.list` lists a property id only under **services** (PaaS cameras such as TP7i).
- `device.property.get` calls that return **DV1026** or **DV1049** for one channel-scoped batch no longer discard values already read for other scopes.
- **Battery** reads `power.battery.info` when `elecPercent` is present but `category` is omitted (UA7L AOV).
- Unsupported `device.property.get` results (**DV1026** / **DV1049**) are remembered per device row so later polls skip those property ids. Batch failures split in half instead of one call per property when quota matters.
- `skip_iot_property_ids` skips only IoT **property** reads (including color-bulb properties). Service-backed sensors keep polling; services have no push.

### [1.4.4]

#### Added

- Color bulbs that report light mode `131800` expose `ImouHaDevice.bulb_light` and `async_set_bulb_light`. The relay ref `11900` is not also registered as the `switch` entity. One property write covers on/off, white brightness and color temperature, hue/saturation/value, or a scene effect.

#### Fixed

- Countdown on a color bulb reads the light relay (`11900`). The relay is no longer a `switch`, so the old lookup raised `KeyError`.
- A brightness-only write while a scene is active switches the bulb to white mode.
- A color-temperature write switches to white mode and does not change either brightness unless brightness is included. A color write switches to color mode and sets hue and saturation without changing the color brightness unless brightness is included.
- Color temperature, hue, saturation, brightness, and color value read from the device are clamped to the thing-model ranges.
- A failed switch, battery, storage, or night-vision read keeps the previous value instead of turning the switch off, showing 0% battery, marking storage abnormal, or clearing the night-vision choices.
- A channel-0 property write repeats at device level with the same resolved device id.
- `deviceOnline` without a channel list uses the device-level status, or offline when that is missing too.
- JSON null ability or channel lists no longer abort device listing.
- `ImouOpenApiClient` accepts an injected aiohttp session and does not close it. Session creation is serialized. Snapshot downloads are capped at 8 MiB.
- Debug logs redact `bindDevice` passwords and strip query strings from stream URLs.

#### Changed

- Default wait before retrying a control on a sleeping device is 5 seconds.
- Ship with Imou Life 1.4.4.

### [1.4.3]

#### Added

- PaaS switch `alarm_pir`: abilities `AlarmPIRV2` and `AlarmPIRV3` read and write `alarmPIR`.
- **Dormant control retry** — user-initiated writes (switches, selects, alarm mode, IoT text/countdown, PaaS camera toggles) that fail with sleep-related platform codes while the device status is **Sleep** wait (default **10 seconds**, configurable in Imou Life **Configure → Polling and cameras**, range 5–60), then **retry the same operation once**. No separate wake API is called first.

#### Changed

- `ImouHaDeviceManager` takes `dormant_write_retry_wait_seconds` (default 10); Imou Life sets it from **Configure → Polling and cameras**.
- Ship with Imou Life 1.4.3.

### [1.4.1]

#### Breaking

- `ImouHaDeviceManager.async_get_device_stream` now returns a short-lived RTSP URL from `getStreamUrl` instead of an HLS address from `getLiveStreamInfo`. The `live_protocol` argument is ignored (kept only so older callers still pass it).

#### Added

- `ImouDeviceManager.async_get_rtsp_stream_url()` — OpenAPI `getStreamUrl`. `productId` is sent only when the device has one (IoT).
- `ImouHaDeviceManager.async_get_device_stream` uses that URL for live view (fetched at pull time, not cached). Shared-account viewers cannot play HLS live addresses; getStreamUrl works for the owner and sharers.
- Listing copies each channel's abilities onto `ImouHaDevice.channel_ability`, so a caller can tell whether that lens supports calling or picture-change / human detection without another ability request.
- `ImouDeviceManager.async_ensure_event_map` / `cached_event_map(product_id)` cache the getProductModel events for an IoT product, so alarm types can be matched without calling that API again.

#### Changed

- Ship with Imou Life 1.4.1.

### [1.4.0]

#### Breaking

- `device.selects["mode"]` and `async_select_option(..., "mode", ...)` are removed. Use `device.alarm_control_panel` and `async_set_alarm_mode`.
- `select_option.to_friendly` / `to_raw` no longer map `"mode"` (`"0"` stays `"0"`, not `"home"`). Use `pyimouapi.alarm_mode`.

#### Added

- IoT switches: pet detection `pet_detect` (ref `18300`), flip image `frame_reverse` (`13500`), wide dynamic range `wide_dynamic` (`19400`), smart tracking `smart_track` (`13300`), prompt sound `play_sound` (`14000`), alarm-linked siren `linkage_siren` (`102000`), alarm-linked white light `linkage_white_light` (`17300`)
- PaaS switches: flip image `FrameReverse` / `frameReverse`, wide dynamic range `WideDynamic` / `wideDynamic`, smart tracking `SmartTrack` / `smartTrack`, prompt sound `PlaySound` / `playSound`, alarm-linked siren `LinkageSiren` / `linkageSiren`, alarm-linked white light `WhiteLight`/`ChnWhiteLight` / `linkageWhiteLight`
- `ImouHaDevice.alarm_control_panel` and `async_set_alarm_mode` for IoT ref `15200`.
- `pyimouapi.pic_decode`: TCM detection, encrypt-key resolution, and `LCOpenPicDecoder.decrypt_bytes`, which decrypts picture bytes the caller downloaded. It binds the official LCOpenSDK's `CDecrypter` rather than `DecryptPicture` / `DecryptPictureEx`, so it needs no `strongDidCheck` call, no access token, and no CA bundle. Both `.so` files must still be loaded: the SDK resolves its OpenSSL symbols out of the client library.
- `ImouHaDevice.device_ability` copied in `ImouHaDeviceManager.build_device` so Home Assistant can tell TCM devices apart
- `pyimouapi.push`: normalize Open Platform event-push payloads, classify alarm vs status `msgType`, IoT `iotEvent` envelope check, event-ref lookup, and picture-URL helpers (`thumbUrl` first, then `picUrlArray` / `picUrlArr` / `picUrl`; each as a list or string)
- `pyimouapi.push.iot_property_values`: extract ref→value maps from `iotProperty` push payloads
- `ImouHaDeviceManager.apply_iot_property_values`: apply an `iotProperty` ref map onto one device

#### Changed

- Ship with Imou Life 1.4.0. Do not install this library under older Imou Life releases that still expect `selects["mode"]`.
- Drop unused IoT switch fallback refs `305000` (`motion_detect`), `115300` (`ab_alarm_sound`), and `104000` / `103800` (`audio_encode_control`). `FKX9UYL4` now skips `14800` and binds `108800` directly.
- `ImouDeviceManager.async_get_devices(fetch_ability_refs=...)` can list without the per-IoT detail call (`False`), or only for a set of device ids. Home Assistant uses this so rediscovery does not re-fetch ability refs for devices it already has.
- `ImouHaDeviceManager.async_update_devices_status` updates many devices in one go and shares `deviceOnline` / `getIotDeviceDetailInfo` across channels of the same physical device id.
- `pyimouapi.push.is_iot_non_event` also accepts `iotProperty` envelopes (not only `iotEvent`).
- `ImouHaDeviceManager.async_update_devices_status(..., skip_iot_property_ids=...)` can skip `getIotDeviceDetailInfo` for given physical device ids and returns the set of ids that still fetched detail; `async_update_device_status` returns the same set for its device. The skip ids are composite physical ids (`compose_iot_device_id`); reuse this method's return set, not the bare `did` from a push.
- A channel missing from a `deviceOnline` payload is marked offline instead of keeping a sticky previous state.
- `async_update_devices_status` raises when every physical-device group fails to fetch online status, so a total outage is visible to the caller. `async_update_device_status` still logs ordinary read failures and returns.

### [1.3.5]

Supersedes the unreleased 1.3.4.1. Nothing was removed from the public API, so this is a drop-in replacement for 1.3.4.

#### Breaking

- `async_get_device_image()` raises the reason a snapshot failed instead of logging it and returning `None`, so a caller can put it in front of a user
- A 5xx response raises `ConnectFailedException` rather than `RequestFailedException`. Callers separating "could not reach the service" from "the request was refused" get the former for gateway and outage responses
- Writing a switch that resolves to no ability raises instead of reporting the write as done
- A refused `appId` / `appSecret` now propagates out of `async_update_device_status()` instead of being logged as a failed read. Callers that treated a status update as never raising will start seeing `InvalidAppIdOrSecretException`, which is what lets them prompt for new credentials; every other read failure is still logged and skipped as before

#### Security

- Debug logging no longer prints the request signature, `token`, or `accessToken`. Turning on debug logs used to write live credentials into the Home Assistant log, which is included verbatim in the diagnostics users attach to bug reports

#### Added

- `ImouDeviceManager.async_bind_device()` — OpenAPI `bindDevice` (device serial + verification code)
- `ImouOpenApiClient.async_download()` and `ImouDeviceManager.async_download()` — snapshot downloads now go through the client's shared session instead of a throwaway one
- `compose_iot_device_id()` — the one place that builds an accessory's composite device id
- A `py.typed` marker, so consumers type check against the annotations shipped here

#### Changed

- Concurrent callers asking for an `accessToken` are coalesced behind a lock into a single request, and a token expiring mid-flight is retried once rather than in a loop
- Listing devices resolves every iot device's ability refs in one concurrent batch instead of one round trip after another
- Service-backed sensors and texts refresh together, as do the switches, selects, and sensors of a single device. A camera carrying a dozen switches no longer spends a dozen sequential requests per poll
- One HTTP session is shared across the client with a capped connection pool
- Status read failures are logged instead of being gathered and silently dropped; cancellation is passed through rather than reported as a failure
- A sleeping device is logged at debug, not info — battery cameras were writing an info line on every poll for as long as they slept
- Log messages are left for the logger to format, so a disabled level costs nothing
- Ref-based entity setup for all six platforms is driven by one table registry rather than six near-identical functions

#### Fixed

- IoT `motion_detect`: skip advertised but unusable refs `14800` and `305000` for product_id `FKX9UYL4` / IPC-K7C (falls through to `108800`); writing `14800` returned `40999` ([Imou-Home-Assistant#77](https://github.com/Imou-OpenPlatform/Imou-Home-Assistant/issues/77)); log at debug when an `excepts` entry skips a matching ref
- Paging stops on a short page rather than on the `count` field. Read as an account total, `count` sent an account holding an exact multiple of the page size asking for pages forever
- A connection is released when a response body fails to read, and when a snapshot download returns a non-200 status. Both used to strand the connection in the pool
- A non-200 response is reported as a request failure carrying the status code. Parsing an error page as JSON used to surface a gateway error as a connection problem
- A failed switch read no longer reads as the switch being on. The gathered exception was an object, and every object is truthy
- Writing a switch that resolves to no abilities no longer raises `IndexError`
- An accessory is addressed with its composite id only when both parent ids are known; a missing parent id used to raise `TypeError` and take down the whole device listing
- The connection cap is per host rather than total. Snapshots are fetched from storage and allowed a far longer budget, so a few of them held every slot in the shared pool while API calls queued past their own deadline and were reported as connection failures
- Listing an account survives one accessory that cannot be read. That device keeps its placeholder refs and is retried by the next listing, instead of costing the caller every other device for as long as it stays unhappy
- Downloads report a network failure as `ConnectFailedException` instead of letting a raw `aiohttp` error escape
- Annotations the package promises its callers are correct, and the type checker runs in CI to keep them that way. The `delegate` property had no return type, which hid fourteen real mismatches from the checker
- Revoked credentials are reported rather than logged. Every read handler swallowed them, so a consumer polling status could not tell a rotated secret from a quiet device and went on showing stale values as current

### [1.3.4]

#### Changed

- Text writes update local entity state optimistically; countdown text no longer sleeps and re-queries after write
- Select `current_option` / `options` for `mode`, `device_volume`, and `night_vision_mode` use stable friendly keys (`home`/`away`/`disarm`, `mute`/`low`/`medium`/`high`, `intelligent`/`fullcolor`/…); IoT numeric codes are mapped at the library boundary (breaking for consumers that compared numeric option strings)

#### Fixed

- PaaS siren: IPC devices omit channel params; non-IPC devices use `channels` array instead of `channelId`
- IoT SirenStart `clientLocalTime` format corrected to `yyyyMMdd'T'HHmmss`
- Collection point placeholder state key renamed to `select_collection_point` (Hassfest-compatible)

### [1.3.3]

#### Added

- Collection point (PTZ preset) support: `getCollection` / `turnCollection` PaaS APIs and IoT `GetCollection` / `TurnCollection` services
- `ImouDeviceManager.async_get_device_collection()` / `async_turn_device_collection()`
- `pyimouapi.collection_point` — parse PaaS / IoT preset name lists; `build_collection_point_options()` for select UIs
- `select.collection_point` on `ImouHaDevice` when the device has `CollectionPoint` ability or IoT refs `21500`/`22000` (placeholder current option; preset order preserved from API)
- Siren start/stop button support: PaaS `sirenStart`/`sirenStop` and IoT refs `25500`/`22200`
- `ImouDeviceManager.async_siren_start()` / `async_siren_stop()`
- `pyimouapi.siren` — `client_local_time_iso()` and `build_siren_start_iot_content()` for IoT SirenStart

#### Changed

- IoT collection point refresh reuses `_get_state_from_properties_or_services` (same path as other service reads)
- Select/switch writes update local entity state optimistically; no post-write cloud read (IoT switch ref path no longer sleeps and re-queries properties)

### [1.3.2]

#### Fixed

- Compare `channelId` as string when matching online status and abilityRefs maps
- Guard empty `deviceList` in `async_get_iot_device_properties`
- Honor `value_type=str` when setting IoT text properties
- Add `async_close` on device managers to close the Open API session

### [1.3.1]

#### Added

- `ImouDeviceManager.async_ensure_event_map` / `async_resolve_event_identifier` for lazy `getProductModel` event ref→identifier caching

### [1.3.0]

#### Changed

- Sensor `PARAM_STATE` values are normalized to `int`/`float` for numeric sensors.
- Added `PARAM_STATE_VARIANT` (`numeric` | `enum`) on sensor entries.
- Added `pyimouapi.sensor.normalize_sensor_state` and `apply_sensor_state`.

### 1.2.9

#### Added

- `async_set_message_callback` on `ImouOpenApiClient` to register or unregister Imou Open Platform message callbacks.
- `ImouDeviceSummary` dataclass and `async_get_device_summaries` on `ImouDeviceManager` for lightweight paginated device listing.

### 1.2.8

#### Changed

- Device status polling uses a single `getIotDeviceDetailInfo` call to read all IoT property refs instead of one `getIotDeviceProperties` call per entity.
- Post-operation single-ref refresh still uses `getIotDeviceProperties` to keep post-write queries lightweight.
- Expanded `pyproject.toml` for dev tooling; `setup.py` reads README via `Path.read_text`.

#### Added

- Debug logs when a property ref is missing in `getIotDeviceDetailInfo` or `getIotDeviceProperties` responses.
- CI workflows (lint, spell, YAML, version-sync, test), contribution docs, and local dev scripts aligned with Imou-Home-Assistant governance.
- Unit tests for property lookup and detail-based device status updates.

---

## 中文

本项目的重要变更均记录于此。

### [2.0.5]

#### 新增

- 新增 `ImouDeviceManager.async_control_location_ptz` 与 `ImouHaDeviceManager.async_control_location_ptz`，调用旧版 `/openapi/controlLocationPTZ` 接口，将云台移动到设备通道（无通道时为 `0`）上的绝对位置 `h`/`v`（-1 到 1）与 `z`（0 到 1）。参数越界抛出 `ValueError`；休眠摄像头返回 `21201` 时与其他控制写入一样重试一次（Imou-Home-Assistant #131）。
- 门锁能力映射：`audio.prompt.level` → `prompt_volume`、`audio.dnd.ringer` → `ringer_dnd`、`image.night.enabled` → `night_vision`、`detection.motion.distance` → `motion_distance`，以及来自 `power.battery.info` `type=1` 的 `battery_lock`。门锁 `power.mode.mode` 值 `5` 映射为 `long_battery_life`。

#### 修复

- 产品详情与 AI Insight 套餐刷新不再吞掉 `InvalidAppIdOrSecretException`。
- 设备分页改为带上限的迭代，遇到重复页即停止；异常行跳过而不中断发现。
- 先校验 token 响应再更新状态；`parse_record_flv_urls` 返回真实备选地址；PTZ 回退成功后才把通道切到 `ptz.aim.relative`。
- 数值型音量读写正确；仅有备用属性时使用设备实际列出的 id 并保留结构字段；`power.battery.info` 兼容门锁上报的 `category=0` 行。

### [2.0.4]

#### 新增

- 支持 v2 智能门锁能力（按 `listProductDetail` 的 `deviceType` 包含 `lock` 门控）：远程开/关锁（`control.lock.open`、`control.lock.close`、`control.lock.invoke`）、门锁状态属性（`control.lock.status`、`control.lock.state`）、远程开门使能开关（`control.lock.remote`），以及全部 12 项 `control.lock.*` 门锁推送事件放行。
- 支持设备工作模式下拉选择（`power.mode.mode` → `power_mode`）及枚举值可读键归一化。

### [2.0.3]

#### 变更

- 2.x 库独立发布为 **`pyimouapi2`**（PyPI 包名与 Python import 包名同步独立），与 Home Assistant Core 内置 `imou` 集成钉住的 `pyimouapi` 1.4.x 彻底隔离，不再在同环境中发生版本覆盖或导入冲突（#117、#121、#125）。
- `device.property.get` 探测返回的可预期错误码（`DV1026`、`DV1049`）降级为 `DEBUG` 日志，减少首次轮询时的无关 `WARNING`。

#### 修复

- 休眠电池摄像头在云端返回 `21201` 时，控制写入（含隐私开关 `close_camera`、PTZ 与收藏点切换）会在配置的等待后重试一次（#119）。
- 云台方向在设备具备 `ptz.aim.relative` 时优先使用它，这样填写的转动时长会传给设备。没有该能力时仍用 `ptz.aim.step`（#132）。
- 彩灯场景写入允许附带只写伴随属性（`light.white.sceneData`、`light.white.sceneTransition`），不要求它们出现在 `detail.page` 能力列表中。
- 能力列表 `capability_ids` 变化时自动刷新 `device.capability.list` 缓存，且刷新暂时失败时保留仍在设备上的已有作用域；`replace_capabilities` 同步更新 `alarm_control_panel` 元数据；FLV 回放传入非法 `record_type` 时抛出 `ValueError`。

### [2.0.2]

#### 修复

- 彩灯场景效果写入时附带 `light.white.sceneData`、`light.white.sceneTransition` 与 `light.white.level=100`，与乐橙 App 一致，静态与动态场景才能真正落到灯上（#120）。

### [2.0.1]

#### 修复

- 每次 OpenAPI POST 与抓图下载都会带上 `Client-Type: HomeAssistant`，包括 Home Assistant 注入共享 `aiohttp` session 的情况。仅靠自建 session 的默认头时，按该头筛选的流量看板会漏记。

### [2.0.0]

#### 破坏性变更

- **实体注册**统一按 `device.detail.page` 的 **`device.capabilityIds`** 与 **`channel.capabilityIds`**（IPC 的 `0` 通道合并设备级标识，与 v1 挂载一致）匹配包内 `v2_target_map.yaml`。**`device.capability.list`** 仅对已选设备/通道请求，用于补充枚举选项、范围、读写方式与作用域。旧物模型 ability refs 与 PaaS 能力名注册表已移除。
- **`ImouHaDeviceManager.async_get_devices`** 支持 `configure_device_ids` / `skip_device_ids`，未勾选设备不请求 `device.capability.list`。
- 所有控制与状态轮询统一走开放平台 V2（**`device.detail.list`**、**`device.property.get/set`**、**`device.service.invoke`**，以及 `capabilityIds` 含 `system.maintenance.rebootInvoke` 时调用 **`device.reboot.execute`**）。多属性读写按作用域拆分为独立请求。
- **`wide_dynamic`** 对应 `image.wdr.mode`，注册为 **select**（不再是 bool 开关）；插座过充保护 **`overcharge_switch`** 改为 **switch**（`control.outlet.overchargeProtection`），不再是功率数值。

#### 新增

- `pyimouapi.capability` — `CapabilitySet`、`applicable_capability_ids`、能力列表与属性/服务客户端、基于映射表的实体注册。
- `v2_target_map.yaml` — Imou Life 已支持功能的 V2 绑定表。
- 推送：V2 `eventId` 与 `device.property.report` 归一化、能力事件门控、推送分类、AI 标签与文案字段抽取。
- 彩灯（`bulb_light`）、插座倒计时 / 过充 / 计量、收藏点、云台、按能力注册的重启，以及产品类型发现。
- 云/本地录像（分页与时间窗）与 HLS/FLV 播放封装、`createDeviceRecordHls`。
- 智见：`insight.cloud` / `search` / `statistics`（识别事件、风险时段、分时段统计），`getDeviceCloud` / `queryDeviceAiInsight`，云套餐暂停映射，`insight_features_active`。
- `detectDeviceSnap`（`deviceSnapDetect`）客户端与结果解析。
- `select_option` / `alarm_mode` 友好键映射。

#### 变更

- 账号无权读取收藏点（`OP1009`）时改为 debug 日志，并保留已有选项，不再每次刷新都打 warning。
- `select_option` 将夜视 raw `"5"` 映射为友好键 `starlight`（写回时再转成 `"5"`）。五档 `audio.volume.level`（`"1"`～`"5"`）保持数字选项；静音 / 低 / 中 / 高 那套不变。
- 与 Imou Life 2.0.0 一起发布。

#### 修复

- 抓图下载会读完整张图片，避免 JPEG 被截断。
- 云台 step 被 DV2116 或 DV1026 拒绝时改调 `ptz.aim.relative`，直到进程重启。
- 自有设备（`source` 为 **bind**）使用云端 HLS（`bindDeviceLive`）。分享设备走 `getStreamUrl` RTSP。不再优先实时 FLV。
- 设备列表显示智见已开通时，状态轮询调用 `queryDeviceAiInsight`，按 `strategyStatus` 写成已开通 / 暂停中 / 未开通。
- 请求超时、HTTP 错误和开放平台错误码会以 warning 打出接口路径；`TimeoutError` 会写进异常文案。
- 本地存储和设备音量按设备级读写（带通道号时存储会卡在假的 `0`）。
- 当 `device.capability.list` 把属性 id 只写在 **services** 里时仍会继续 `property` 轮询（如 TP7i）。
- 通道级 `property.get` 返回 **DV1026** / **DV1049** 时不再丢掉已成功读到的其他作用域。
- **电池**：`power.battery.info` 无 `category` 时仍解析 `elecPercent`（UA7L AOV）。
- **DV1026** / **DV1049** 记入拒绝列表并二分拆批，减少无效 OpenAPI 次数。
- `skip_iot_property_ids` 只跳过 IoT 的 **property** 读取（含彩灯属性）。靠 service 的传感器继续轮询；service 没有推送。

### [1.4.4]

#### 新增

- 上报灯光模式 `131800` 的彩色灯泡使用 `ImouHaDevice.bulb_light` 与 `async_set_bulb_light`。继电器 `11900` 不再同时注册为 `switch`。一次属性写入覆盖开关、白光亮度与色温、色调/饱和度/明度，或场景效果。

#### 修复

- 彩色灯泡的倒计时改为读取灯的继电器 `11900`。继电器不再注册为 `switch`，旧查找会 `KeyError`。
- 场景亮着时若只写亮度，会切回白光模式。
- 只写色温会切到白光，并且不会改两套亮度，除非同时带了亮度。只写颜色会切到彩光，并写入色调和饱和度；颜色明度只有在同时带了亮度时才改。
- 从设备读回的色温、色调、饱和度、白光亮度和颜色明度会钳到物模型范围。
- 开关、电量、存储或夜视模式读取失败时保留上一次的值，不再写成关、0% 电量、存储异常或清空夜视选项。
- 通道 0 的属性会再用同一解析后的设备 id 写一次设备级属性。
- `deviceOnline` 没有通道列表时使用设备级状态；连这个也没有则标为离线。
- 能力或通道列表为 JSON null 时不再让整次设备列表失败。
- `ImouOpenApiClient` 可注入 aiohttp 会话且不会关闭它。会话创建串行化。快照下载上限 8 MiB。
- 调试日志遮住绑定密码，并去掉拉流地址上的查询参数。

#### 变更

- 休眠设备控制失败后的默认重试等待改为 5 秒。
- 与 Imou Life 1.4.4 一起发布。

### [1.4.3]

#### 新增

- PaaS 开关 `alarm_pir`：能力 `AlarmPIRV2`、`AlarmPIRV3` 读写 `alarmPIR`。
- **休眠设备控制重试**：用户触发的写操作（开关、选择、布防模式、IoT 文本/倒计时、PaaS 摄像头能力开关）在设备状态为 **休眠** 且平台返回与休眠相关的错误码时，**等待可配置秒数**（默认 **10 秒**，Imou Life **配置 → 轮询与摄像头**，范围 5–60）后对**同一操作重试一次**；不先调用单独唤醒接口。

#### 变更

- `ImouHaDeviceManager` 支持 `dormant_write_retry_wait_seconds`（默认 10）；由 Imou Life 配置页写入。
- 与 Imou Life 1.4.3 一起发布。

### [1.4.1]

#### 破坏性变更

- `ImouHaDeviceManager.async_get_device_stream` 现返回 `getStreamUrl` 的短时 RTSP 地址，不再返回 `getLiveStreamInfo` 的 HLS 地址。`live_protocol` 参数会被忽略（仅为兼容旧调用方保留）。

#### 新增

- `ImouDeviceManager.async_get_rtsp_stream_url()` — OpenAPI `getStreamUrl`。仅在设备有 `productId` 时才传（IoT）。
- `ImouHaDeviceManager.async_get_device_stream` 用该 URL 做直播（拉流时现取，不缓存）。分享者无法播放 HLS 直播地址；getStreamUrl 对主账号和分享者都可用。
- 列出设备时把每路通道的能力写到 `ImouHaDevice.channel_ability`，调用方据此判断该镜头是否支持呼叫、画面变化或人形检测，不必再查一次能力。
- `ImouDeviceManager.async_ensure_event_map` / `cached_event_map(product_id)` 缓存物模型产品的 getProductModel 事件表，匹配告警类型时不用每次再调接口。

#### 变更

- 与 Imou Life 1.4.1 一起发布。

### [1.4.0]

#### 破坏性变更

- 移除 `device.selects["mode"]` 与 `async_select_option(..., "mode", ...)`。请改用 `device.alarm_control_panel` 与 `async_set_alarm_mode`。
- `select_option.to_friendly` / `to_raw` 不再映射 `"mode"`（`"0"` 仍是 `"0"`，不会变成 `"home"`）。请改用 `pyimouapi.alarm_mode`。

#### 新增

- IoT 开关：宠物检测 `pet_detect`（ref `18300`）、画面翻转 `frame_reverse`（`13500`）、宽动态 `wide_dynamic`（`19400`）、智能追踪 `smart_track`（`13300`）、设备提示音 `play_sound`（`14000`）、告警联动警笛 `linkage_siren`（`102000`）、告警联动白光灯 `linkage_white_light`（`17300`）
- PaaS 开关：画面翻转 `FrameReverse`/`frameReverse`、宽动态 `WideDynamic`/`wideDynamic`、智能追踪 `SmartTrack`/`smartTrack`、设备提示音 `PlaySound`/`playSound`、告警联动警笛 `LinkageSiren`/`linkageSiren`、告警联动白光灯 `WhiteLight`/`ChnWhiteLight`/`linkageWhiteLight`
- `ImouHaDevice.alarm_control_panel` 与 `async_set_alarm_mode`（IoT ref `15200`）。
- `pyimouapi.pic_decode`：TCM 判定、加密密钥解析，以及 `LCOpenPicDecoder.decrypt_bytes`（解密调用方自行下载好的图片字节）。它绑定官方 LCOpenSDK 的 `CDecrypter`，而非 `DecryptPicture` / `DecryptPictureEx`，因此不需要 `strongDidCheck`、不需要 access token、也不需要 CA 证书；但两个 `.so` 仍须同时加载：SDK 的 OpenSSL 符号由 client 库提供。
- `ImouHaDeviceManager.build_device` 会拷贝 `device_ability`，供 Home Assistant 识别 TCM 设备
- `pyimouapi.push`：开放平台事件推送消息体归一化、报警/状态 `msgType` 分类、IoT `iotEvent` 信封判定、event ref 抽取、图片 URL 辅助函数（先 `thumbUrl`，再 `picUrlArray` / `picUrlArr` / `picUrl`；可以是数组或字符串）
- `pyimouapi.push.iot_property_values`：从 `iotProperty` 推送正文抽出 ref→值映射
- `ImouHaDeviceManager.apply_iot_property_values`：将 `iotProperty` 的 ref 映射写入单台设备

#### 变更

- 与 Imou Life 1.4.0 一起发布。不要在仍依赖 `selects["mode"]` 的旧版 Imou Life 上单独安装本库。
- 去掉未使用的 IoT 开关回退 ref：`305000`（`motion_detect`）、`115300`（`ab_alarm_sound`）、`104000` / `103800`（`audio_encode_control`）。`FKX9UYL4` 现为跳过 `14800` 后直接绑 `108800`。
- `ImouDeviceManager.async_get_devices(fetch_ability_refs=...)` 可在列举时跳过每台 IoT 的 detail 调用（`False`），或只对给定 device id 集合拉取。Home Assistant 用它让重新发现不再为已有设备重取 ability refs。
- `ImouHaDeviceManager.async_update_devices_status` 一次更新多台设备，并在同一物理 device id 的各通道间共享 `deviceOnline` / `getIotDeviceDetailInfo`。
- `pyimouapi.push.is_iot_non_event` 现也放行 `iotProperty` 信封（不再仅限 `iotEvent`）。
- `ImouHaDeviceManager.async_update_devices_status(..., skip_iot_property_ids=...)` 可跳过指定物理 device id 的 `getIotDeviceDetailInfo`，并返回仍拉取详情的 id 集合；`async_update_device_status` 对其单台设备返回同一集合。跳过集合里的 id 是复合物理 id（`compose_iot_device_id`），应复用本方法的返回值，不要塞推送里的裸 `did`。
- `deviceOnline` 响应中缺少的通道改为判离线，而不再沿用上一轮的在线缓存。
- `async_update_devices_status` 在每个物理设备组都拉不到在线状态时向上抛错，以便调用方把整轮轮询标为失败。`async_update_device_status` 仍只记录普通读失败并返回。

### [1.3.5]

取代未发布的 1.3.4.1。未删除任何公共 API，可作为 1.3.4 的直接替代。

#### 破坏性变更

- `async_get_device_image()` 在抓图失败时抛出原因，而不再仅打日志并返回 `None`，便于调用方展示给用户
- 5xx 响应改为抛出 `ConnectFailedException` 而非 `RequestFailedException`。区分「连不上服务」与「请求被拒绝」的调用方，对网关/宕机类响应会得到前者
- 写入开关时若解析不到任何能力，改为抛错，而不再假装写入成功
- 被拒绝的 `appId`/`appSecret` 会从 `async_update_device_status()` 向上抛出，而不再当作普通读失败打日志。原先假定状态更新永不抛错的调用方会开始收到 `InvalidAppIdOrSecretException`，从而可提示重新输入凭证；其余读失败仍按原样记录并跳过

#### 安全

- Debug 日志不再打印请求签名、`token` 或 `accessToken`。此前开启 debug 会把有效凭证写入 Home Assistant 日志，并原样出现在用户提交缺陷时附带的诊断信息中

#### 新增

- `ImouDeviceManager.async_bind_device()` — 封装 OpenAPI `bindDevice`（设备序列号 + 验证码）
- `ImouOpenApiClient.async_download()` 与 `ImouDeviceManager.async_download()` — 抓图下载改走客户端共享 session，不再每次新建临时连接
- `compose_iot_device_id()` — 统一生成配件复合设备 ID
- 增加 `py.typed` 标记，便于消费方按本库附带的注解做类型检查

#### 变更

- 并发获取 `accessToken` 会经锁合并为一次请求；飞行中过期只重试一次，不再循环重试
- 列举设备时，各 IoT 设备的能力 refs 改为并发一批解析，而不再逐个串行请求
- 基于服务的 sensor/text 一并刷新；同一设备的 switch/select/sensor 也一并刷新。带十几个开关的摄像头不再每轮串行打十几次请求
- 客户端共用一个 HTTP session，并限制连接池大小
- 状态读取失败改为记日志，而不再收集后静默丢弃；取消会向上传递，而不当作失败上报
- 休眠设备改为 debug 日志而非 info — 电池相机休眠期间原先每轮轮询都会打一条 info
- 日志文案留给 logger 再格式化，关闭对应级别时几乎无开销
- 六个平台的基于 ref 的实体装配改由一张表注册驱动，而不再是六份近乎相同的函数

#### 修复

- IoT `motion_detect`：对 `FKX9UYL4`（IPC-K7C）跳过宣称但不可用的 refs `14800`/`305000`（回落到 `108800`）；写 `14800` 会返回 `40999`（[Imou-Home-Assistant#77](https://github.com/Imou-OpenPlatform/Imou-Home-Assistant/issues/77)）；`excepts` 跳过匹配 ref 时以 debug 记录
- 分页在短页时结束，而不再依赖 `count` 字段。若把 `count` 当账号总数，页大小刚好整除时会一直请求下一页
- 响应体读取失败或抓图非 200 时会释放连接；此前都会把连接卡在池里
- 非 200 响应按带状态码的请求失败上报。原先把错误页当 JSON 解析，会把网关错误表现成连接问题
- 开关读取失败不再被当成「开」。收集到的异常是对象，而对象恒为真
- 写入开关时若解析不到能力，不再抛出 `IndexError`
- 仅在两个父级 ID 都已知时才用复合 ID 寻址配件；缺少父 ID 时原先会抛 `TypeError` 并拖垮整次设备列举
- 连接上限改为按主机而非全局。抓图来自存储且超时更长，少数抓图会占满共享池，导致 API 调用排队超时并被报成连接失败
- 列举账号时，单个配件读失败不再拖垮整账号；该设备保留占位 refs，下次列举再试，而不再让其余设备一起不可用
- 下载网络失败改为抛出 `ConnectFailedException`，而不再让原始 `aiohttp` 错误外泄
- 修正对外承诺的注解，并在 CI 跑类型检查。`delegate` 属性原先缺少返回类型，掩盖了十四处真实不匹配
- 凭证失效改为向上报告而非仅打日志。原先各读处理器都吞掉该错误，轮询方无法区分密钥轮换与安静设备，会继续把过期值当成当前状态

### [1.3.4]

#### 变更

- 文本写入改为乐观更新本地实体状态；倒计时文本写入后不再休眠并重新查询
- `mode`、`device_volume`、`night_vision_mode` 的 select `current_option`/`options` 改为稳定友好键（`home`/`away`/`disarm`、`mute`/`low`/`medium`/`high`、`intelligent`/`fullcolor`/…）；IoT 数字码在库边界映射（对仍比较数字选项字符串的调用方为破坏性变更）

#### 修复

- PaaS 警号：IPC 设备省略通道参数；非 IPC 设备使用 `channels` 数组而非 `channelId`
- IoT SirenStart 的 `clientLocalTime` 格式修正为 `yyyyMMdd'T'HHmmss`
- 收藏点占位状态键重命名为 `select_collection_point`（兼容 Hassfest）

### [1.3.3]

#### 新增

- 收藏点（云台预置位）支持：PaaS `getCollection`/`turnCollection` 与 IoT `GetCollection`/`TurnCollection`
- `ImouDeviceManager.async_get_device_collection()` / `async_turn_device_collection()`
- `pyimouapi.collection_point` — 解析 PaaS/IoT 预置位名称列表；`build_collection_point_options()` 供 select UI 使用
- 设备具备 `CollectionPoint` 能力或 IoT refs `21500`/`22000` 时，在 `ImouHaDevice` 上提供 `select.collection_point`（当前选项为占位；预置位顺序与 API 一致）
- 警号启停按钮：PaaS `sirenStart`/`sirenStop` 与 IoT refs `25500`/`22200`
- `ImouDeviceManager.async_siren_start()` / `async_siren_stop()`
- `pyimouapi.siren` — 为 IoT SirenStart 提供 `client_local_time_iso()` 与 `build_siren_start_iot_content()`

#### 变更

- IoT 收藏点刷新复用 `_get_state_from_properties_or_services`（与其他服务读取同路径）
- Select/switch 写入改为乐观更新本地状态，写入后不再读云端（IoT switch ref 路径不再休眠并重查属性）

### [1.3.2]

#### 修复

- 匹配在线状态与 abilityRefs 映射时，将 `channelId` 按字符串比较
- `async_get_iot_device_properties` 对空 `deviceList` 做防护
- 设置 IoT 文本属性时尊重 `value_type=str`
- 设备管理器增加 `async_close` 以关闭 Open API session

### [1.3.1]

#### 新增

- `ImouDeviceManager.async_ensure_event_map` / `async_resolve_event_identifier`：惰性缓存 `getProductModel` 的事件 ref→identifier

### [1.3.0]

#### 变更

- 数值型 sensor 的 `PARAM_STATE` 规范化为 `int`/`float`
- sensor 条目增加 `PARAM_STATE_VARIANT`（`numeric` | `enum`）
- 增加 `pyimouapi.sensor.normalize_sensor_state` 与 `apply_sensor_state`

### 1.2.9

#### 新增

- `ImouOpenApiClient` 增加 `async_set_message_callback`，用于注册/注销开放平台消息回调
- `ImouDeviceSummary` 数据类与 `ImouDeviceManager.async_get_device_summaries`，用于轻量分页列举设备

### 1.2.8

#### 变更

- 设备状态轮询改为一次 `getIotDeviceDetailInfo` 读取全部 IoT 属性 refs，而不再每个实体一次 `getIotDeviceProperties`
- 操作后的单 ref 刷新仍用 `getIotDeviceProperties`，保持写入后查询轻量
- 扩展 `pyproject.toml` 开发工具配置；`setup.py` 用 `Path.read_text` 读取 README

#### 新增

- `getIotDeviceDetailInfo` / `getIotDeviceProperties` 响应缺少属性 ref 时增加 debug 日志
- CI（lint/spell/YAML/version-sync/test）、贡献文档与本地开发脚本，与 Imou-Home-Assistant 治理对齐
- 属性查找与基于 detail 的设备状态更新的单元测试
