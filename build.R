# Ouvrir IGEAT-ULB.Rproj puis lancer source("build.R").
(function() {
    script <- "scripts/build_release.py"
    if (!file.exists(script)) stop("Ouvrez le projet IGEAT-ULB.Rproj avant de lancer ce script.")
    candidates <- if (.Platform$OS.type == "windows") c("py", "python", "python3") else c("python3", "python")
    for (cmd in candidates) {
        exe <- Sys.which(cmd)
        if (!nzchar(exe)) next
        args <- if (cmd == "py") "-3" else character()
        version <- tryCatch(suppressWarnings(system2(exe, c(args, "--version"), stdout = TRUE, stderr = TRUE)),
                            error = function(e) character())
        if (!any(grepl("^Python 3[.]", version))) next
        status <- system2(exe, c(args, script))
        if (status != 0L) stop("La création du ZIP a échoué.")
        message("ZIP créé dans ", normalizePath("dist"))
        return(invisible(NULL))
    }
    stop("Python 3 introuvable. Vérifiez le PATH et relancez RStudio.")
})()
