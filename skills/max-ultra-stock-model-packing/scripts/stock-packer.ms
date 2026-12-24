/* Max Ultra MCP stock model packing helper.
 * Drives the installed 3DGROUND Model Packer through its own MaxScript API (MODEL_PACKER_API).
 * It never edits Model Packer files. Every public function returns one JSON string.
 * Load it with max_run_script_file, then call MaxUltraStockPacker.<function> through max_execute.
 */

-- Retained across evaluations so the agent can call it in later requests.
global MaxUltraStockPacker

struct MaxUltraStockPackerStruct (
    modelPackerGuid = "ef032600-6d09-41fd-a02d-1e666853a8be",
    entryFileName = "ModelPacker.mse",
    textListLimit = 50,
    -- Wizard steps in Model Packer's order; a preset's [STEP] section turns each one on or off.
    stepNames = #("transform", "info", "description", "preview", "advanced", "extra", "pack"),

    -- ---------- JSON output ----------

    fn jsonText sourceValue = (
        local sourceString = sourceValue as string
        local escapedText = ""
        for index in 1 to sourceString.count do (
            local character = sourceString[index]
            case character of (
                "\"": escapedText += "\\\""
                "\\": escapedText += "\\\\"
                "\n": escapedText += "\\n"
                "\r": escapedText += "\\r"
                "\t": escapedText += "\\t"
                default: escapedText += character
            )
        )
        return "\"" + escapedText + "\""
    ),

    fn jsonBool flagValue = (
        return (if (flagValue == true) then "true" else "false")
    ),

    fn jsonTextList textList = (
        local jsonParts = ""
        local shownCount = amin #(textList.count, textListLimit)
        for index in 1 to shownCount do (
            if (index > 1) do jsonParts += ","
            jsonParts += jsonText textList[index]
        )
        return "[" + jsonParts + "]"
    ),

    fn jsonPairs pairList = (
        local jsonParts = ""
        for index in 1 to pairList.count do (
            if (index > 1) do jsonParts += ","
            jsonParts += (jsonText pairList[index][1]) + ":" + pairList[index][2]
        )
        return "{" + jsonParts + "}"
    ),

    -- ---------- Model Packer location ----------

    fn packageFolderList = (
        local folderList = #()
        local tempRoot = (getDir #temp) as string
        append folderList (pathConfig.appendPath tempRoot modelPackerGuid)
        local runtimeObject = undefined
        try (runtimeObject = if (globalVars.isGlobal #MaxPkg) then (globalVars.get #MaxPkg) else undefined) catch ()
        if (runtimeObject != undefined) do (
            try (
                for rootPath in (runtimeObject.packageRoots()) do appendIfUnique folderList (pathConfig.appendPath (rootPath as string) modelPackerGuid)
            ) catch ()
        )
        -- Installation layout used before MaxPkg.
        append folderList (pathConfig.appendPath tempRoot "ModelPacker")
        return folderList
    ),

    fn packageFolder = (
        for folderPath in (packageFolderList()) do (
            if (doesFileExist (pathConfig.appendPath folderPath entryFileName)) do return folderPath
        )
        return ""
    ),

    fn entryPath = (
        local folderPath = packageFolder()
        if (folderPath == "") do return ""
        return pathConfig.appendPath folderPath entryFileName
    ),

    fn installedVersion folderPath = (
        local manifestPath = pathConfig.appendPath folderPath "manifest.json"
        if (not (doesFileExist manifestPath)) do return ""
        local manifestContent = (dotNetClass "System.IO.File").ReadAllText manifestPath
        local versionMatch = (dotNetClass "System.Text.RegularExpressions.Regex").Match manifestContent "\"version\"\\s*:\\s*\"([^\"]+)\""
        if (not versionMatch.Success) do return ""
        return versionMatch.Groups.Item[1].Value
    ),

    -- Model Packer opens a modal license dialog on start when no key is stored, which would block 3ds Max.
    -- Only the presence of a key is reported; the key itself is never read out.
    fn isLicenseKeyStored folderPath = (
        if (folderPath == "") do return false
        for licensePath in (getFiles (pathConfig.appendPath folderPath "*.license")) do (
            if ((getIniSetting licensePath "LICENSE" "KEY") != "") do return true
        )
        return false
    ),

    fn status = (
        local folderPath = packageFolder()
        local pairList = #(
            #("installed", jsonBool (folderPath != "")),
            #("packageFolder", jsonText folderPath),
            #("version", jsonText (if (folderPath == "") then "" else installedVersion folderPath)),
            #("licenseKeyStored", jsonBool (isLicenseKeyStored folderPath)),
            #("maxPkgAvailable", jsonBool (globalVars.isGlobal #MaxPkg)),
            #("maxVersion", jsonText ((maxVersion())[8] as string))
        )
        return jsonPairs pairList
    ),

    -- Starts an install or update through MaxPkg. The install runs in the background; poll status() afterwards.
    fn install = (
        if (not (globalVars.isGlobal #MaxPkg)) do (
            return jsonPairs #(#("started", "false"), #("error", jsonText "MAXPKG_NOT_AVAILABLE"))
        )
        local installResult = undefined
        local errorMessage = ""
        try (installResult = (globalVars.get #MaxPkg).install modelPackerGuid) catch (errorMessage = getCurrentException())
        local isStarted = false
        local resultMessage = ""
        if (installResult != undefined) do (
            try (isStarted = installResult.success == true) catch ()
            try (resultMessage = installResult.message as string) catch ()
            if (resultMessage == "") do try (resultMessage = installResult.errorMessage as string) catch ()
        )
        return jsonPairs #(#("started", jsonBool isStarted), #("message", jsonText resultMessage), #("error", jsonText errorMessage))
    ),

    -- ---------- Presets ----------

    fn presetFiles = (
        local folderPath = packageFolder()
        if (folderPath == "") do return #()
        return getFiles (pathConfig.appendPath folderPath "*.prst")
    ),

    fn presetFileByName presetName = (
        for presetPath in (presetFiles()) do (
            if (stricmp (getIniSetting presetPath "INDEX" "NAME") presetName == 0) do return presetPath
        )
        return ""
    ),

    fn restrictionPairs presetPath = (
        local pairList = #()
        for restrictionKey in (getIniSetting presetPath "RESTRICT") do (
            append pairList #(restrictionKey, jsonText (getIniSetting presetPath "RESTRICT" restrictionKey))
        )
        return pairList
    ),

    fn isPresetFlagOn presetPath sectionName keyName = (
        return (getIniSetting presetPath sectionName keyName) == "true"
    ),

    fn stepPairs presetPath = (
        local pairList = #()
        for index in 1 to stepNames.count do (
            append pairList #(stepNames[index], jsonBool (isPresetFlagOn presetPath "STEP" (index as string)))
        )
        return pairList
    ),

    fn sectionPairs presetPath sectionName = (
        local pairList = #()
        for keyName in (getIniSetting presetPath sectionName) do (
            append pairList #(keyName, jsonText (getIniSetting presetPath sectionName keyName))
        )
        return pairList
    ),

    -- What the agent must collect for this preset: only the fields of steps and groups the preset keeps.
    fn neededInputList presetPath = (
        local inputList = #("modelName")
        local isInfoOn = isPresetFlagOn presetPath "STEP" "2"
        if (isInfoOn and isPresetFlagOn presetPath "GROUP" "INFO_MANUFACTURER") do join inputList #("manufacturer", "productUrl")
        if (isInfoOn and isPresetFlagOn presetPath "GROUP" "INFO_TAGS") do append inputList "tags"
        if (isInfoOn and isPresetFlagOn presetPath "GROUP" "INFO_ADDITIONAL") do join inputList #("modeller", "site")
        if (isInfoOn and isPresetFlagOn presetPath "GROUP" "CUSTOM_FIELDS") do append inputList "custom1"
        if (isPresetFlagOn presetPath "STEP" "3") do append inputList "overview"
        if (isPresetFlagOn presetPath "STEP" "4") do append inputList "previews"
        return inputList
    ),

    fn presetSummary presetPath = (
        return jsonPairs #(
            #("name", jsonText (getIniSetting presetPath "INDEX" "NAME")),
            #("file", jsonText (getFilenameFile presetPath)),
            #("web", jsonText (getIniSetting presetPath "INDEX" "WEB")),
            #("isDefault", jsonBool ((getIniSetting presetPath "INDEX" "DEFAULT") == "true")),
            #("packType", jsonText (getIniSetting presetPath "INDEX" "PACK_TYPE")),
            #("steps", jsonPairs (stepPairs presetPath)),
            #("neededInputs", jsonTextList (neededInputList presetPath)),
            #("restrictions", jsonPairs (restrictionPairs presetPath)),
            #("groups", jsonPairs (sectionPairs presetPath "GROUP")),
            #("pack", jsonPairs (sectionPairs presetPath "PACK"))
        )
    ),

    fn presets = (
        local presetParts = ""
        local presetPathList = presetFiles()
        for index in 1 to presetPathList.count do (
            if (index > 1) do presetParts += ","
            presetParts += presetSummary presetPathList[index]
        )
        return "{\"presets\":[" + presetParts + "]}"
    ),

    fn preset presetName = (
        local presetPath = presetFileByName presetName
        if (presetPath == "") do return jsonPairs #(#("error", jsonText "PRESET_NOT_FOUND"))
        return presetSummary presetPath
    ),

    -- ---------- Checks ----------

    fn bitmapClassList = (
        local classList = #(BitmapTexture)
        if (globalVars.isGlobal #CoronaBitmap) do append classList (globalVars.get #CoronaBitmap)
        if (globalVars.isGlobal #VRayBitmap) do append classList (globalVars.get #VRayBitmap)
        return classList
    ),

    fn bitmapFileName bitmapMap = (
        local mapFileName = ""
        try (mapFileName = bitmapMap.filename) catch ()
        if (mapFileName == undefined or mapFileName == "") do try (mapFileName = bitmapMap.HDRIMapName) catch ()
        if (mapFileName == undefined) do mapFileName = ""
        return mapFileName as string
    ),

    fn missingTextureList nodeList = (
        local missingList = #()
        local seenMaps = #()
        for sceneNode in nodeList where sceneNode.material != undefined do (
            for mapClass in (bitmapClassList()) do (
                for bitmapMap in (getClassInstances mapClass target: sceneNode.material) where (findItem seenMaps bitmapMap == 0) do (
                    append seenMaps bitmapMap
                    local mapFileName = bitmapFileName bitmapMap
                    if (mapFileName == "") then (
                        appendIfUnique missingList (sceneNode.name + ": " + bitmapMap.name + " has no file")
                    ) else (
                        local resolvedPath = mapPaths.getFullFilePath mapFileName
                        if (resolvedPath == "" or not (doesFileExist resolvedPath)) do appendIfUnique missingList (sceneNode.name + ": " + (filenameFromPath mapFileName))
                    )
                )
            )
        )
        return missingList
    ),

    fn smoothIterations sceneNode = (
        local highestIterations = 0
        for modifierItem in sceneNode.modifiers do (
            local iterationCount = 0
            try (iterationCount = modifierItem.iterations) catch ()
            if (modifierItem.enabled and classOf iterationCount == Integer and iterationCount > highestIterations) do highestIterations = iterationCount
        )
        return highestIterations
    ),

    fn isPivotAtBottomCenter sceneNode tolerance = (
        local nodeMin = sceneNode.min
        local nodeMax = sceneNode.max
        local bottomCenter = [(nodeMin.x + nodeMax.x) / 2.0, (nodeMin.y + nodeMax.y) / 2.0, nodeMin.z]
        return (distance sceneNode.pivot bottomCenter) <= tolerance
    ),

    fn preflight presetName: "" = (
        local blockers = #()
        local warnings = #()
        local selectedNodes = selection as array
        local geometryNodes = for sceneNode in selectedNodes where (superClassOf sceneNode == GeometryClass and classOf sceneNode != TargetObject) collect sceneNode
        local cameraNames = for sceneNode in selectedNodes where superClassOf sceneNode == Camera collect sceneNode.name
        local lightNames = for sceneNode in selectedNodes where superClassOf sceneNode == Light collect sceneNode.name
        local folderPath = packageFolder()
        local presetPath = ""

        if (folderPath == "") do append blockers "MODEL_PACKER_NOT_INSTALLED"
        if (folderPath != "" and not (isLicenseKeyStored folderPath)) do append blockers "MODEL_PACKER_LICENSE_NOT_ACTIVATED"
        if (selectedNodes.count == 0) do append blockers "NOTHING_SELECTED"
        if (selectedNodes.count > 0 and geometryNodes.count == 0) do append blockers "NO_GEOMETRY_SELECTED"
        if (maxFilePath == "") do append blockers "SCENE_NOT_SAVED"
        if (maxFilePath != "" and getSaveRequired()) do append warnings "SCENE_HAS_UNSAVED_CHANGES"

        if (presetName != "") do (
            presetPath = presetFileByName presetName
            if (presetPath == "") do append blockers "PRESET_NOT_FOUND"
        )
        local restrictionList = if (presetPath == "") then #() else restrictionPairs presetPath
        if (presetPath != "") do (
            if ((getIniSetting presetPath "RESTRICT" "CAMERAS") == "false" and cameraNames.count > 0) do append blockers "PRESET_FORBIDS_CAMERAS"
            if ((getIniSetting presetPath "RESTRICT" "LIGHTS") == "false" and lightNames.count > 0) do append blockers "PRESET_FORBIDS_LIGHTS"
        )

        local smoothLimit = 0
        if (presetPath != "") do (
            local limitText = getIniSetting presetPath "RESTRICT" "MAX_MESHSMOOTH"
            if (limitText != "") do try (smoothLimit = limitText as integer) catch ()
            if (smoothLimit == undefined) do smoothLimit = 0
        )
        local oversmoothedNames = #()
        if (smoothLimit > 0) do (
            for sceneNode in geometryNodes where (smoothIterations sceneNode) > smoothLimit do append oversmoothedNames sceneNode.name
        )
        if (oversmoothedNames.count > 0) do append blockers "SMOOTH_ITERATIONS_OVER_PRESET_LIMIT"

        local missingTextures = missingTextureList geometryNodes
        if (missingTextures.count > 0) do append blockers "MISSING_TEXTURES"

        local seenNames = #()
        local duplicateNames = #()
        for sceneNode in selectedNodes do (
            if (findItem seenNames (toLower sceneNode.name) > 0) then appendIfUnique duplicateNames sceneNode.name else append seenNames (toLower sceneNode.name)
        )
        if (duplicateNames.count > 0) do append warnings "DUPLICATE_OBJECT_NAMES"

        local unmaterialedNames = for sceneNode in geometryNodes where sceneNode.material == undefined collect sceneNode.name
        if (unmaterialedNames.count > 0) do append warnings "OBJECTS_WITHOUT_MATERIAL"

        local polygonCount = 0
        local sizeText = "[0,0,0]"
        local pivotOffNames = #()
        if (geometryNodes.count > 0) do (
            local boundsMin = geometryNodes[1].min
            local boundsMax = geometryNodes[1].max
            for sceneNode in geometryNodes do (
                boundsMin = [amin #(boundsMin.x, sceneNode.min.x), amin #(boundsMin.y, sceneNode.min.y), amin #(boundsMin.z, sceneNode.min.z)]
                boundsMax = [amax #(boundsMax.x, sceneNode.max.x), amax #(boundsMax.y, sceneNode.max.y), amax #(boundsMax.z, sceneNode.max.z)]
                try (polygonCount += (getPolygonCount sceneNode)[1]) catch ()
            )
            local modelSize = boundsMax - boundsMin
            sizeText = "[" + (modelSize.x as string) + "," + (modelSize.y as string) + "," + (modelSize.z as string) + "]"
            local pivotTolerance = 0.01 * (amax #(modelSize.x, modelSize.y, modelSize.z, 0.001))
            for sceneNode in geometryNodes where not (isPivotAtBottomCenter sceneNode pivotTolerance) do append pivotOffNames sceneNode.name
        )
        if (pivotOffNames.count > 0) do append warnings "PIVOT_NOT_AT_BOTTOM_CENTER"

        local pairList = #(
            #("ready", jsonBool (blockers.count == 0)),
            #("blockers", jsonTextList blockers),
            #("warnings", jsonTextList warnings),
            #("preset", jsonText presetName),
            #("steps", jsonPairs (if (presetPath == "") then #() else stepPairs presetPath)),
            #("neededInputs", jsonTextList (if (presetPath == "") then #() else neededInputList presetPath)),
            #("restrictions", jsonPairs restrictionList),
            #("selectedCount", selectedNodes.count as string),
            #("geometryCount", geometryNodes.count as string),
            #("polygonCount", polygonCount as string),
            #("systemUnits", jsonText (units.SystemType as string)),
            #("displayUnits", jsonText (units.DisplayType as string)),
            #("sizeInSystemUnits", sizeText),
            #("cameras", jsonTextList cameraNames),
            #("lights", jsonTextList lightNames),
            #("missingTextures", jsonTextList missingTextures),
            #("oversmoothed", jsonTextList oversmoothedNames),
            #("duplicateNames", jsonTextList duplicateNames),
            #("withoutMaterial", jsonTextList unmaterialedNames),
            #("pivotNotAtBottomCenter", jsonTextList pivotOffNames),
            #("scene", jsonText maxFileName),
            #("sceneSaveRequired", jsonBool (getSaveRequired()))
        )
        return jsonPairs pairList
    ),

    -- ---------- Packing ----------

    fn closeModelPackerWindow = (
        -- Best effort: only the Model Packer window that pack() itself opened through fileIn.
        try (
            if (globalVars.isGlobal #__Floater_ModelPacker) do (
                local packerFloater = globalVars.get #__Floater_ModelPacker
                if (packerFloater != undefined and packerFloater.open) do closeRolloutFloater packerFloater
            )
        ) catch ()
        return true
    ),

    fn reselectByNames nodeNames = (
        local foundNodes = #()
        for nodeName in nodeNames do (
            local sceneNode = getNodeByName nodeName exact: true
            if (sceneNode != undefined) do append foundNodes sceneNode
        )
        if (foundNodes.count > 0) then select foundNodes else clearSelection()
        return foundNodes.count
    ),

    fn pack presetName: "" archivePath: "" modelName: "" manufacturer: "" productUrl: "" modeller: "" site: "" tags: "" overview: "" custom1: "" previews: #() pivot: #none resetXForm: false boxTrick: false snapshot: false detachTrick: false moveToCenter: false = (
        local blockers = #()
        local folderPath = packageFolder()
        local entryFilePath = entryPath()
        local archiveFolder = if (archivePath == "") then "" else getFilenamePath archivePath
        local archiveBaseName = if (archivePath == "") then "" else getFilenameFile archivePath

        if (entryFilePath == "") do append blockers "MODEL_PACKER_NOT_INSTALLED"
        if (folderPath != "" and not (isLicenseKeyStored folderPath)) do append blockers "MODEL_PACKER_LICENSE_NOT_ACTIVATED"
        if (maxFilePath == "") do append blockers "SCENE_NOT_SAVED"
        if (maxFilePath != "" and getSaveRequired()) do append blockers "SCENE_HAS_UNSAVED_CHANGES"
        if (selection.count == 0) do append blockers "NOTHING_SELECTED"
        if (modelName == "") do append blockers "MODEL_NAME_REQUIRED"
        if (presetName == "" or (presetFileByName presetName) == "") do append blockers "PRESET_NOT_FOUND"
        if (archiveFolder == "" or not (pathConfig.isAbsolutePath archivePath)) do append blockers "ARCHIVE_PATH_NOT_ABSOLUTE"
        if (archiveFolder != "" and not (doesDirectoryExist archiveFolder)) do append blockers "ARCHIVE_FOLDER_NOT_FOUND"
        if (archiveFolder != "" and archiveBaseName != "") do (
            if ((getFiles (archiveFolder + archiveBaseName + ".*")).count > 0 or doesDirectoryExist (archiveFolder + archiveBaseName)) do append blockers "ARCHIVE_ALREADY_EXISTS"
        )
        if (not (isKindOf previews Array)) do append blockers "PREVIEWS_NOT_AN_ARRAY"
        if (isKindOf previews Array) do (
            for previewPath in previews where not (doesFileExist previewPath) do appendIfUnique blockers "PREVIEW_FILE_NOT_FOUND"
        )
        if (findItem #(#none, #bottom, #center, #top) pivot == 0) do append blockers "PIVOT_NOT_SUPPORTED"
        if ((missingTextureList (selection as array)).count > 0) do append blockers "MISSING_TEXTURES"

        -- Preset minimums apply only to the steps and fields the preset keeps.
        local warnings = #()
        local presetPath = if (presetName == "") then "" else presetFileByName presetName
        if (presetPath != "") do (
            local neededInputs = neededInputList presetPath
            local minimumPreviews = 0
            local minimumTags = 0
            try (minimumPreviews = (getIniSetting presetPath "RESTRICT" "MIN_PREVIEWS") as integer) catch ()
            try (minimumTags = (getIniSetting presetPath "RESTRICT" "MIN_TAGS") as integer) catch ()
            if (minimumPreviews == undefined) do minimumPreviews = 0
            if (minimumTags == undefined) do minimumTags = 0
            local tagCount = (for tagText in (filterString tags ",") where (trimLeft (trimRight tagText)) != "" collect tagText).count
            if (findItem neededInputs "previews" > 0 and isKindOf previews Array and previews.count < minimumPreviews) do append blockers "TOO_FEW_PREVIEWS_FOR_PRESET"
            if (findItem neededInputs "tags" > 0 and tagCount < minimumTags) do append blockers "TOO_FEW_TAGS_FOR_PRESET"
            if (findItem neededInputs "previews" == 0 and isKindOf previews Array and previews.count > 0) do append warnings "PRESET_SKIPS_PREVIEW_STEP"
            if (findItem neededInputs "overview" == 0 and overview != "") do append warnings "PRESET_SKIPS_DESCRIPTION_STEP"
        )

        if (blockers.count > 0) do (
            return jsonPairs #(#("status", jsonText "blocked"), #("blockers", jsonTextList blockers), #("warnings", jsonTextList warnings))
        )

        local scenePath = maxFilePath + maxFileName
        local selectedNames = for sceneNode in selection collect sceneNode.name
        local packStatus = undefined
        local isPresetApplied = false
        local errorMessage = ""

        -- Values read by the struct defaults below, as in Model Packer's own Batch Pack. They need names
        -- unlike the struct members: a default such as 'site' = site would read the member itself.
        local inputFileName = archiveFolder + archiveBaseName
        local inputModelName = modelName
        local inputManufacturer = manufacturer
        local inputProductUrl = productUrl
        local inputModeller = modeller
        local inputSite = site
        local inputTags = tags
        local inputOverview = overview
        local inputCustom1 = custom1
        local inputPreviews = deepCopy previews
        local inputPivot = pivot
        local inputResetXForm = resetXForm
        local inputBoxTrick = boxTrick
        local inputSnapshot = snapshot
        local inputDetachTrick = detachTrick
        local inputMoveToCenter = moveToCenter

        ::MODEL_PACKER_USE_API = true
        try (
            fileIn entryFilePath
            local packerApi = ::MODEL_PACKER_API()
            isPresetApplied = packerApi.usePreset presetName
            if (isPresetApplied == true) then (
                packerApi.inputData (
                    struct maxUltraStockPackInput (
                        'filename' = inputFileName,
                        'name' = inputModelName,
                        'manufacturer' = inputManufacturer,
                        'product_url' = inputProductUrl,
                        'modeller' = inputModeller,
                        'site' = inputSite,
                        'tags' = inputTags,
                        'overview' = inputOverview,
                        'custom1' = inputCustom1,
                        'previews' = inputPreviews,
                        'doPivot' = inputPivot,
                        'doResetXForm' = inputResetXForm,
                        'doBoxTrick' = inputBoxTrick,
                        'doSnapshot' = inputSnapshot,
                        'doDetachTrick' = inputDetachTrick,
                        'doMoveToCenterScene' = inputMoveToCenter
                    )
                )
                setQuietMode true
                packStatus = packerApi.beginPack()
            ) else (
                errorMessage = "Model Packer did not accept the preset."
            )
        ) catch (
            errorMessage = getCurrentException()
        )
        setQuietMode false
        ::MODEL_PACKER_USE_API = undefined
        closeModelPackerWindow()

        -- In API mode Model Packer resets the scene after packing and does not reopen it.
        local isSceneReopened = false
        if (stricmp (maxFilePath + maxFileName) scenePath != 0) do (
            isSceneReopened = loadMaxFile scenePath useFileUnits: true quiet: true
        )
        local reselectedCount = reselectByNames selectedNames

        local outputFiles = getFiles (archiveFolder + archiveBaseName + ".*")
        local outputFolder = archiveFolder + archiveBaseName
        if (doesDirectoryExist outputFolder) do append outputFiles outputFolder

        return jsonPairs #(
            #("status", jsonText (if (packStatus == undefined) then "error" else packStatus as string)),
            #("presetApplied", jsonBool isPresetApplied),
            #("outputs", jsonTextList outputFiles),
            #("sceneReopened", jsonBool isSceneReopened),
            #("currentScene", jsonText (maxFilePath + maxFileName)),
            #("reselectedCount", reselectedCount as string),
            #("warnings", jsonTextList warnings),
            #("error", jsonText errorMessage)
        )
    )
)

MaxUltraStockPacker = MaxUltraStockPackerStruct()
MaxUltraStockPacker.status()
