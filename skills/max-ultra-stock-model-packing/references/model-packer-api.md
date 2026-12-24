# Model Packer API

3DGROUND Model Packer exposes a MaxScript struct, `MODEL_PACKER_API`. Its public manual is <https://3dground.net/en/manual/model-packer-api>; Model Packer's own Batch Pack rollout is the reference caller. `scripts/stock-packer.ms` wraps it so that every call is safe from the MCP bridge. These facts were read from Model Packer 2.0.92.

## How the API is started

1. Set the global flag `::MODEL_PACKER_USE_API = true`. Model Packer then opens its window off screen and skips its own confirmation dialogs.
2. `fileIn` the installed entry `ModelPacker.mse`. With MaxPkg it is in `<3ds Max temp>\ef032600-6d09-41fd-a02d-1e666853a8be\`; older installs used `<3ds Max temp>\ModelPacker\`.
3. Create the API object: `api = ::MODEL_PACKER_API()`.
4. `api.usePreset "<preset name>"`: false when the name is unknown, and Model Packer falls back to its first preset.
5. `api.inputData (struct ... (...))`: pass a struct definition; Model Packer instantiates it.
6. Select the model, then `setQuietMode true`, `api.beginPack()`, `setQuietMode false`.
7. Set the flag back to `undefined`.

`beginPack` returns `false` when the model name or file name is empty or nothing is selected. Otherwise it returns `#packed_success`, `#none_selected`, `#copyright_violation`, or `#textues_error` (spelled so in Model Packer).

## Presets

Presets are `.prst` INI files (UTF-16) in the Model Packer folder, one or more per stock site. `[INDEX] NAME` is the name `usePreset` takes. `[STEP] 1` to `7` switch the wizard steps on or off, in this order: Model Transform, Model Info, Model Description, Preview, Advanced, Extra, Pack. `[GROUP]` switches the Model Info groups (`INFO_MANUFACTURER`, `INFO_TAGS`, `INFO_ADDITIONAL`, `CUSTOM_FIELDS`, and others). `[RESTRICT]` holds the limits, and `[PACK]` and `[NAMING]` the packing and naming rules. The helper reads these files directly and turns them into `steps`, `neededInputs`, `restrictions`, `groups`, and `pack`; it never writes them.

## Traps the helper handles

- **Scene reset.** In API mode Model Packer turns off its own "save before pack" option. After packing it resets 3ds Max and does not reopen the scene. The helper requires a saved scene without unsaved changes, then reopens it and reselects the model.
- **Missing textures.** With the quiet flag, Model Packer does not stop on missing textures and still returns `#packed_success`. The helper blocks packing when a selected material has a bitmap without a file.
- **License dialog.** With no stored license key, Model Packer opens a modal license dialog on start, which blocks the 3ds Max main thread. The helper refuses to start Model Packer then.
- **Copyright tags.** When Model Packer finds another author's tracking tags in the model, it can show a message box and returns `#copyright_violation`. Report it; never try to get around it.
- **3DS export** is switched off in API mode, because it opens modal dialogs.
- **Overwrite.** The helper refuses an archive name that already exists.
- **Struct defaults.** A default in the `inputData` struct must read a variable whose name differs from the member: `'site' = site` reads the member itself and fails with "Bad structure member thunk". The helper copies every value to an `input...` local first.

## Verified result

On 2026-12-24 in 3ds Max 2027 with Model Packer 2.0.92 and the 3DSKY preset, a saved five-object test model was packed with `packed_success`. The zip held the `.max` saved for 3ds Max 2024, an FBX export, the renamed texture, and `index.txt` with the name, polygon count, units, dimensions, and preset. The source scene file stayed unchanged and was reopened with the same selection, and the Model Packer window was closed.

## `MaxUltraStockPacker.pack` arguments

All are keyword arguments. Strings must be valid MaxScript literals: escape `"` and `\` in names and texts, and pass paths as verbatim literals such as `@"D:\Stock\Chair Oslo"`.

| Argument | Meaning |
|---|---|
| `presetName:` | Preset name from `presets()`, such as `"3DSKY"`. Required. |
| `archivePath:` | Absolute path of the archive without extension, in an existing folder. Required. |
| `modelName:` | Model name. Required. |
| `tags:` | Comma-separated tags. |
| `overview:` | Description. |
| `manufacturer:`, `productUrl:`, `modeller:`, `site:`, `custom1:` | Optional info fields; leave empty when unknown. |
| `previews:` | Array of existing image paths; the first is the main preview. |
| `pivot:` | `#none` (default), `#bottom`, `#center`, or `#top`. |
| `resetXForm:`, `boxTrick:`, `snapshot:`, `detachTrick:`, `moveToCenter:` | Model Packer's geometry fixes; default `false`. Use one only after the user agrees. |

Example call through `max_execute`:

```maxscript
MaxUltraStockPacker.pack presetName:"3DSKY" archivePath:@"D:\Stock\Chair Oslo" modelName:"Chair Oslo" tags:"chair, armchair, scandinavian, wood, fabric" overview:"Scandinavian lounge chair with oak legs and wool upholstery." previews:#(@"D:\Stock\renders\chair-oslo-01.jpg", @"D:\Stock\renders\chair-oslo-02.jpg") pivot:#bottom
```

The result JSON has `status`, `presetApplied`, `outputs`, `sceneReopened`, `currentScene`, `reselectedCount`, and `error`; a blocked call returns `status` `blocked` with `blockers`.
