---
name: max-ultra-stock-model-packing
description: Prepare a finished 3ds Max model for a 3D stock site and pack it with the user's installed 3DGROUND Model Packer through its own MaxScript API - install or update Model Packer through MaxPkg, check the model against the site preset (cameras, lights, smoothing, textures, names, pivot, scale), make previews, pack the archive, reopen the scene, and verify the output. Use when the user asks to pack, prepare, or get a model ready for 3dsky, 3ddd, CGTrader, 3DExport, CGMood, 3dground or another stock site, or to run Model Packer for them. Uploading to a site happens only after a separate explicit yes. Do not use to model, texture, or render a scene from scratch.
---

# Max Ultra Stock Model Packing

Turn the selected, finished model into a stock-ready archive with the user's own Model Packer, then prove the result. Model Packer does the packing; this skill installs it, checks the model before Model Packer sees it, calls its API safely, and restores the user's scene. Never edit Model Packer's own files or settings.

[scripts/stock-packer.ms](scripts/stock-packer.ms) wraps the API. Load it once with `max_run_script_file` (activity `Load stock packing helper`); it defines the global `MaxUltraStockPacker` and returns `status()`. Call its functions through `max_execute` with a specific activity such as `Check stock model preflight`. Every function returns one JSON string. Read [references/model-packer-api.md](references/model-packer-api.md) before calling `pack`.

## Workflow

1. **Select the instance** with `max_list_instances`. Work serially.
2. **Model Packer present?** `MaxUltraStockPacker.status()`.
   - `installed` false: ask the user once whether to install Model Packer through MaxPkg. On yes, call `MaxUltraStockPacker.install()`; it starts a background install. Poll `status()` a few times a few seconds apart, at most about two minutes. If `maxPkgAvailable` is false, ask the user to start MaxPkg or install Model Packer from maxpkg.dev themselves.
   - To update an installed copy, ask first, then use the same `install()` call.
   - `licenseKeyStored` false: stop. Model Packer then opens a modal license dialog on start, which would block 3ds Max and this connection. Ask the user to open Model Packer once, activate their license, and close it. Never type, read out, or ask for the key.
3. **Pick the preset for the site.** Each stock site has its own Model Packer preset, and presets differ in which steps they run and what they ask for. `MaxUltraStockPacker.presets()` lists every installed preset with its site (`web`), and `MaxUltraStockPacker.preset "<name>"` returns one:
   - `steps`: which of Model Packer's seven wizard steps the preset runs (`transform`, `info`, `description`, `preview`, `advanced`, `extra`, `pack`). A step that is off is skipped by Model Packer, so do not prepare anything for it.
   - `neededInputs`: the only fields to collect for this preset, such as just `modelName` for 3DSKY, or name, manufacturer, tags, overview, and previews for 3DGROUND.NET.
   - `restrictions`: `MIN_PREVIEWS`, `MIN_TAGS`, `CAMERAS`, `LIGHTS`, `MAX_MESHSMOOTH`.
   - `groups` and `pack`: the info groups and the packing rules (export formats, naming, renaming, Corona conversion). Read them to tell the user what Model Packer will do to the copy it packs.

   Match the preset to the site the user named. Names are case-insensitive, such as `3DSKY`, `GreatCatalog`, or `3DGROUND.NET`. When no preset fits or two could, ask with the list. Never pack for one site with another site's preset.
4. **Select the model.** Use the user's selection, or select the model objects by name after confirming them. Do not select scene helpers, cameras, or lights unless the preset allows them and the user wants them.
5. **Preflight.** `MaxUltraStockPacker.preflight presetName:"<preset>"`. Fix nothing silently. Report `blockers` and `warnings` in plain words and agree each fix with the user first:
   - `MISSING_TEXTURES`: find and relink the files, or stop. Model Packer in API mode packs even with missing textures, so this check is the only guard.
   - `PRESET_FORBIDS_CAMERAS` or `PRESET_FORBIDS_LIGHTS`: leave them out of the selection.
   - `SMOOTH_ITERATIONS_OVER_PRESET_LIMIT`: lower TurboSmooth or MeshSmooth iterations to the preset limit.
   - `PIVOT_NOT_AT_BOTTOM_CENTER`: offer `pivot:#bottom` in `pack`, or fix it yourself after a yes.
   - `DUPLICATE_OBJECT_NAMES`, `OBJECTS_WITHOUT_MATERIAL`: rename or assign after a yes.
   - Check `sizeInSystemUnits` against the real object: a chair is about 0.8-1 m tall, not 80 m. Wrong scale is a blocker for any stock site.
   - `SCENE_NOT_SAVED` or `SCENE_HAS_UNSAVED_CHANGES`: see step 7.
6. **Previews and texts, only what the preset needs.** Collect only the `neededInputs` of the chosen preset.
   - `previews` (preview step on): Model Packer packs the previews it is given; the first one is the main preview. Make them with `max-ultra-camera-composition` and `max-ultra-renderer-settings`, or use renders the user already has. Meet `MIN_PREVIEWS`. When the preview step is off, pass no previews.
   - `tags`: comma-separated, at least `MIN_TAGS`.
   - `overview` (description step on): what the model really is, its style and materials.
   - `manufacturer`, `productUrl`, `modeller`, `site`, `custom1`: only facts the user gave; never invent a manufacturer, product URL, or designer. Leave them empty when unknown.

   Show the texts to the user before packing. `pack` blocks too few previews or tags for the preset and warns about inputs the preset skips.
7. **Save.** Model Packer resets 3ds Max after packing, and `pack` reopens the scene from its saved file. So the scene must be saved and have no unsaved changes. Ask before saving: `max_scene_save` to the current file, or to a new path the user names.
8. **Pack.** Ask for the output folder. Then call `MaxUltraStockPacker.pack` with the arguments listed in the Model Packer API reference, and `timeout_ms` of several minutes for big models. `pack` refuses to overwrite an existing archive.
9. **Verify.** Pass only when `status` is `packed_success`, `outputs` lists the archive, and the scene is back (`currentScene` is the saved file and `reselectedCount` matches). List the archive contents with PowerShell (`Expand-Archive` to a temporary folder, or `[System.IO.Compression.ZipFile]::OpenRead`): the `.max` file, maps, previews, and the info `.ini`. Report the archive path, size, and what is inside.

On any other `status`, report it in plain words (`none_selected`, `copyright_violation`, `textues_error`, `error` with its `error` text) and stop. Do not retry a failed pack blindly.

## Upload to a stock site

After a verified archive, offer the upload once, in one line:

> I can upload this to <site> for you. Say yes and sign in to <site> in your browser, and I will fill in the form.

Then follow [references/stock-upload.md](references/stock-upload.md). An offer is not consent; a yes to pack is not a yes to upload.

## Non-negotiable boundaries

- Never change Model Packer files, presets, settings, or its license file. Use only `MODEL_PACKER_API` through the helper.
- Never install, update, save the scene, change the model, or upload without the user's yes for that step.
- Never type passwords or license keys, read cookies or tokens, or accept terms on the user's behalf.
- Do not invent model data, licences, manufacturers, or test results. Report only what the tools returned.
- Keep local paths, user names, and the package GUID out of public texts and images.
