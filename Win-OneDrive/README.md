# Win-OneDrive

A Windows recipe pair: Microsoft OneDrive, the 64-bit `OneDriveSetup.exe` that Microsoft's update feed names for its production ring, checked against the feed's SHA-256 and by its Authenticode signature, with the version label read from the signed file itself.

**Status. NOT run under AutoPkg: this recipe set is new; nothing of it has run with `autopkg run`, the package tool, a Cimian repository, a share or a PC, and nothing was imported or installed. Read on 2026-12-11: `https://g.live.com/1rewlive5skydrive/OneDriveProductionV2` answered `302` to a file on `https://oneclient.sfx.ms/Win/Prod/` (a name of 40 hex digits, `_1.xml`), which answered `200` with an XML feed of 33342 bytes: a `root` element with three `update` elements (throttle 100 with currentversion `26.213.1101.0009`, throttle 50 with `26.218.1108.0006`, throttle 1 with `26.228.1122.0003`) and an XML signature; the `amd64binary` of the first names `https://oneclient.sfx.ms/Win/Installers/26.213.1101.0009/amd64/OneDriveSetup.exe`. That file was downloaded (149628264 bytes) and its SHA-256 was the feed's. `https://go.microsoft.com/fwlink/?linkid=844652`, the address that Microsoft's page "Install the sync app per-machine" links for the latest release, redirected to the same file that day. The processors were run on that file on 2026-12-11, outside `autopkg run`: `OneDriveInfoProvider` read the live feed, `ChecksumVerifier` passed, `AuthenticodeVerifier` with this recipe's arguments printed `Signature verified: ... signed by CN=Microsoft Corporation, O=Microsoft Corporation, L=Redmond, ST=Washington, C=US, timestamp Dec 2 07:35:03 2026 GMT`, and `WindowsExeVersion` took `26.213.1101.0009` from the ProductVersion string (`ProductName` `Microsoft OneDrive`, `CompanyName` `Microsoft Corporation`); a copy with one byte changed was refused by the signature step. NOT established: a run under `autopkg run` (with an override and its trust information); a dry run or a real run of either importer; whether `/allusers /silent` installs silently for the whole machine when the Cimian client runs the file as SYSTEM, and its exit code (the switches were given as those of the community Chocolatey package; that package's script was NOT read here; `/allusers` is on Microsoft's page, `/silent` is not); whether the installed program reports the label as its version; any install check; any install on a PC. When a run fails, STOP: nothing was written (a run that fails before the import writes nothing). Read the feed and the file's properties, correct the recipe, and only then look at the trust information. Never accept new trust information first to make a failure go away.**

| Recipe | Identifier | What it does |
| --- | --- | --- |
| `OneDrive-Win.download.recipe` | `com.github.serrc-techops.download.OneDrive-Win` | Reads Microsoft's update feed with `OneDriveInfoProvider` (in this folder), downloads the 64-bit `OneDriveSetup.exe` of the full rollout, checks it against the feed's SHA-256 (`ChecksumVerifier`) and its signature (`AuthenticodeVerifier`), then reads its version from the signed file (`WindowsExeVersion`) |
| `OneDrive.cimian.recipe` | `com.github.serrc-techops.cimian.OneDrive` | Parent: the download recipe. Hands the file and its label to `CimianImporter`, which publishes it as a new version of the item into any Cimian repository (a copy of the repository's newest pkginfo of the item, with what belongs to the installer file replaced), or says that nothing is new |
| `OneDrive.pcman.recipe` | `com.github.serrc-techops.pcman.OneDrive` | Parent: the download recipe. Hands the file and its label to the package tool (`pcman`), which publishes it as a new version of the template item, or says that nothing is new |

**Three recipes.** The download recipe is the parent of both of the others. `OneDrive.cimian.recipe` is for any Cimian repository: its last step is `CimianImporter`, and no other tool is needed. `OneDrive.pcman.recipe` is the package tool's way, with `PcmanImporter`. The section "With any Cimian repository" comes first below, then "With the package tool (pcman)".

The steps of the download recipe are `OneDriveInfoProvider`, `URLDownloader`, `EndOfCheckPhase`, and the shared steps `ChecksumVerifier`, `AuthenticodeVerifier` and `WindowsExeVersion`. Neither importer recipe stops on an unchanged download, so an import that failed is tried again at the next run. The shared processors are in `../Win-SharedProcessors/` and `../Win-PcmanProcessors/` (`PcmanImporter`); see their READMEs.

Below, `pcman` stands for
`<the package tool's folder>/.venv/bin/python3 <the package tool's folder>/bin/pcman`.

## How the feed is read

The Windows OneDrive client asks Microsoft's update feed which version to take. `OneDriveInfoProvider` reads the feed of the production ring, `https://g.live.com/1rewlive5skydrive/OneDriveProductionV2`, as the client's own ring feed:

- **One redirect, to one host.** The fixed address answered with a redirect on 2026-12-11. The processor follows no redirect by itself: it reads the `Location`, and accepts exactly one, only to `https` on `oneclient.sfx.ms`, with no user name, no port, no query and no fragment, and a path `/Win/Prod/<name>.xml`. A second redirect, any other address, or a status that is not `200` stops the run. Each answer has a size limit (1 MiB; the feed was 33342 bytes); each connect and each read of the socket waits at most 120 seconds, but there is no limit on the total time of an answer (a server that sends slowly can hold a run longer).
- **No entity is expanded.** The XML is refused when it declares a document type, an entity or a notation, refers to an external entity, or is not well-formed.
- **The full rollout only.** The feed lists several `update` elements: on 2026-12-11 one with `throttle="100"` and two newer ones with throttles 50 and 1, read here as rollouts to part of the PCs (no Microsoft document that defines `throttle` was read). The processor takes exactly one `update` with `throttle="100"` (none or two stops the run) and never a staged one. Its `currentversion` must be four numbers.
- **The 64-bit installer only.** That `update` must have exactly one `amd64binary`. Its `url` must be exactly `https://oneclient.sfx.ms/Win/Installers/<currentversion>/amd64/OneDriveSetup.exe`, and its `sha256hash` must be base64 of exactly 32 bytes (written canonically). The `binary` and `arm64binary` elements, the patches and the codecs are not read.

It outputs `url`, `version` (the feed's `currentversion` as written, such as `26.213.1101.0009`) and `expected_sha256` (the feed's hash as lower-case hex), and sets nothing unless every check passed. With `-v` it prints:

    Feed read from https://oneclient.sfx.ms/Win/Prod/<name>.xml.
    Full rollout (throttle 100): version <version>, https://oneclient.sfx.ms/Win/Installers/<version>/amd64/OneDriveSetup.exe
    Not used: 2 staged update element(s) with throttle 50, 1.
    Feed's SHA-256: <the hash>

(seen on 2026-12-11 when the processor read the live feed outside `autopkg run`).

## What protects, and what does not

**The download is verified twice.** Right after `EndOfCheckPhase`:

1. `ChecksumVerifier` checks the downloaded file against the feed's SHA-256. This ties the file to the feed: the file is the one that the feed names.
2. `AuthenticodeVerifier` (see `../Win-SharedProcessors/README.md`) checks the file with `osslsigncode`, and stops the run unless the signature covers the file (every byte except the checksum field, the certificate table's entry in the header and the certificate table, which must hold the signature and nothing else; the certificates inside the signature are not covered); the certificate that signed has exactly the subject `CN=Microsoft Corporation`, `O=Microsoft Corporation`, `L=Redmond`, `ST=Washington`, `C=US`, and no `OU`; its chain ends in the pinned root `microsoft-root-2010` (Microsoft Root Certificate Authority 2010), and the chain of the timestamp in the same root; the signature has a timestamp that the tool verified; and the CRLs of the signing and the timestamp certificate could be read and do not list them. This ties the file to Microsoft, independently of the feed and of either web server.

Both importers accept a real run only when the hash of the file they import is the hash that one of the two steps checked.

**Read on 2026-12-11** with `osslsigncode` 2.16 from the downloaded file: signed with SHA-256, the signing certificate issued by `Microsoft Windows Code Signing PCA 2024`, whose certificate names `Microsoft Root Certificate Authority 2010` as its issuer (and `http://www.microsoft.com/pki/certs/MicRooCerAut_2010-06-23.crt` as the place of that certificate); the timestamp of 2026-12-02 07:35:03 GMT from `Microsoft Time-Stamp Service` under `Microsoft Time-Stamp PCA 2010`, under the same root. The root was not pinned in this repository before: it was added to `../Win-SharedProcessors/` for this recipe, from Microsoft's own site over HTTPS (see that folder's README, "The pinned roots", for the two sources and what was compared).

**What does not protect.**

- **The feed and the file come from the same vendor**, and the feed's own XML signature is NOT verified by this recipe. Someone who can change the feed can name another file and its hash; the hash check then passes, and only the signature step stands between that file and the repository.
- **The signature does not prove that a release is harmless**: a bad release that Microsoft itself signed passes. Nor that Microsoft's key was not stolen before the certificate was revoked; nor that a certificate revoked within the last CRL period is caught (the CRL comes over HTTP, and an older one that is still valid can be handed over); nor anything about the intermediate's revocation (only the signing certificate's CRL is read).
- **The root issues for all of Microsoft's products.** The name fields cannot tell OneDrive from another Microsoft program; `WindowsExeVersion` does: the version resource lies inside what the signature covers, and its `ProductName` must be `Microsoft OneDrive` and its `CompanyName` `Microsoft Corporation`.
- **An older release, signed for real**, passes the signature step; the feed's version and the version resource must agree, and the importers do not publish a version that the repository has. Whether they refuse an older version than the newest is theirs (see their READMEs).
- When Microsoft's next certificate names another place or name, or chains to another root, the step stops the run until a person has looked and changed the recipe: that is intended.
- **The step needs `osslsigncode`** (`brew install osslsigncode`) and HTTP access to the CRL addresses in Microsoft's certificates; without either it stops the run, also a dry run.

**Every override that uses the signature step needs its trust renewed** after this change of `../Win-SharedProcessors/` (a new root in `AuthenticodeVerifier.py` changes the processor's hash): see "When a recipe or a processor changes upstream".

## The label is the signed file's version, and the feed's version must equal it

The label that the importers get is the `ProductVersion` of the downloaded file, as `WindowsExeVersion` reads it after the signature step, and the feed's `currentversion` must equal it as text (`expected_version`), or the run stops. On 2026-12-11 both were `26.213.1101.0009`; the fixed file information of the file holds the numbers 26, 213, 1101 and 9 (`26.213.1101.9`, the form that the community Chocolatey package uses).

**The leading zeros stay in the label.** The Cimian client compares versions by their numbers, so `26.213.1101.0009` and `26.213.1101.9` are one version to it. On 2026-12-11 `CimianImporter`'s copy of the client's comparison and the package tool's own comparison (a copy of the tool's code, not run on the build machine) were called with this label: both read it as the same version as `26.213.1101.9` and as higher than `1.0`, and the package tool found no problem with the label and no build-date reading. Neither importer has run with it. Microsoft's page "Install the sync app per-machine" gives a registry value `Version` under `HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\OneDrive` with an example in the same form with leading zeros; whether the installed program writes exactly the label there is NOT established.

## Run every override with `--override-dir`

**Give `--override-dir=<the Windows overrides folder>` to every `autopkg run`, `autopkg verify-trust-info` and `autopkg update-trust-info`, together with the override's path. Without it AutoPkg does not treat the file as an override: it skips the trust check with one warning line (`... is missing trust info ... Proceeding...`) and runs the recipe, and a changed processor is not caught. If that line ever appears in a run of an override, stop: the run was not checked.** (Seen with AutoPkg 2.9.0 on 2026-10-01 for another recipe of this repository.)

## With any Cimian repository

This way needs AutoPkg and nothing of the owner's: no package tool. It uses `OneDrive.cimian.recipe` and the processor `CimianImporter` of `../Win-SharedProcessors/` (its README says how the template is chosen, which keys of the pkginfo are replaced, and what a person completes by hand). PyYAML is needed in the Python that runs AutoPkg; AutoPkg's own Python has it.

**Line numbers.** A file and a line of the Cimian client that this section names are from `windowsadmins/cimian` at commit `e10498b`, as `../Win-SharedProcessors/README.md` gives them; not checked against a later version.

**The download of this program is verified by its hash and its signature** (see "What protects, and what does not"). `CimianImporter` accepts a real run because the steps set `checksum_verified` and `signature_verified` with the hash of the EXE. Without them it REFUSES a real run (nothing is published) unless the override sets `cimian_allow_unverified` to true.

### 1. What must exist first

1. **The recipe repository is added to AutoPkg**, so that its folders are in AutoPkg's search directories:

       autopkg repo-add <the URL of the recipe repository>

   This matters because `make-override` (step 2) takes a recipe NAME and refuses a path.

2. **The repository's root, as an AutoPkg preference** (or later in the override):

       defaults write com.github.autopkg CIMIAN_REPO -string "<the Cimian repository's root>"

   The root is the folder that has `pkgs/` and `pkgsinfo/`. The share must be mounted; `CimianImporter` never makes the root, `pkgs/` or `pkgsinfo/`.

3. **`osslsigncode` on the build machine** (`brew install osslsigncode`): the step `AuthenticodeVerifier` looks for it only in `/opt/homebrew/bin` and `/usr/local/bin`. Without it every run stops, also a dry run.

4. **The item.** The item's name is the recipe's input `CIMIAN_NAME`, `onedrive`. If the repository has an item of that name, its newest pkginfo (by the client's order of versions) is the template, and its catalogs, arguments, scripts and checks are carried into the new version. The recipe's `pkginfo` (the display name `Microsoft OneDrive` and the developer `Microsoft`) does not change a template: a key that the template lacks is added, a key that the template has with another value keeps the template's, and a NOTE names each. If the repository has no item of that name, the first real run builds a pkginfo from the recipe's `pkginfo` and the inputs, in the catalog `Development`.

   **What a person completes by hand for an `.exe`, in the override's `pkginfo` or in the template:** the silent arguments (`installer: {args: [/allusers, /silent]}` if they prove right on a test PC; `args` is the key the client reads, `UpdateModels.cs:772-773`) and an install check (`installs`, or `check`), because without a check the client treats the item as not installed unless the ManagedInstalls registry has a trace of it (`StatusService.cs:194-219` and `:268-298`). The recipe's `pkginfo` does NOT give the silent arguments: they are not tested.

### 2. Make the override INTO THE WINDOWS OVERRIDES FOLDER

First check that no other recipe has the same name. AutoPkg takes the first match by name and says nothing about the others:

    autopkg list-recipes | grep -i OneDrive-Win
    autopkg list-recipes | grep -i OneDrive.cimian

Each name must be listed once, from this repository. (Not run: the lines of the output are not known.) Then make the override:

    autopkg make-override --override-dir=<the Windows overrides folder> OneDrive.cimian

**Why: without `--override-dir` the override lands in AutoPkg's normal overrides folder, and a nightly script that runs every override there would run it too.** It writes `<the Windows overrides folder>/OneDrive.cimian.recipe` with the trust information of the recipes and the processors. **Open the written file and read `ParentRecipe`: it must be `com.github.serrc-techops.cimian.OneDrive`**; another value means that AutoPkg found another recipe of the same name.

### 3. First try: a dry run

Run the override BY PATH and with `--override-dir`:

    autopkg run -v --override-dir=<the Windows overrides folder> <the Windows overrides folder>/OneDrive.cimian.recipe

**Why by path:** the recipe's identifier runs the recipe itself, not the override, and the recipe itself never leaves the dry run.

Expected (not run): the lines of `OneDriveInfoProvider` (see "How the feed is read"), `SHA-256 verified: ...`, `Signature verified: OneDriveSetup.exe, signed by CN=Microsoft Corporation, ...`, the two lines of `WindowsExeVersion`, then, from `CimianImporter`:

    WARNING: DRY RUN. Nothing was written, because cimian_dry_run is on. Set cimian_dry_run to false in the override for a real run.
    Would write <CIMIAN_NAME> <version>: pkgsinfo/<the item's folder>/<CIMIAN_NAME>-<version>.yaml and pkgs/<the item's folder>/<CIMIAN_NAME>-<version>.exe (<size> bytes).

If the repository has no item of this name, a line `No template: the pkginfo is built from the inputs.` comes too. If it has this version already, the line is `Nothing new: <CIMIAN_NAME> <version> is in the repository already ...` instead. That is correct.

### 4. Switch a real run on

    /usr/libexec/PlistBuddy -c 'Add :Input:cimian_dry_run bool false' \
        <the Windows overrides folder>/OneDrive.cimian.recipe
    autopkg verify-trust-info --override-dir=<the Windows overrides folder> <the Windows overrides folder>/OneDrive.cimian.recipe

That one line is enough: the hash and the signature steps verify the download. Do not use `-k cimian_dry_run=false` instead: on the command line it applies to every recipe of that run.

### 5. The real run, the catalogs, the second run

1. The real run, by path again:

       autopkg run --override-dir=<the Windows overrides folder> <the Windows overrides folder>/OneDrive.cimian.recipe

   Expected (not run): `Published <CIMIAN_NAME> <version> (...). Build the catalogs with makecatalogs.` and a report row with the result `published`. Neither file replaces another (where the share does not allow hard links: do not run two runs of one item at the same time).

2. **Build the catalogs with Cimian's `makecatalogs`.** Without it no PC sees the new version.

3. The second run, by path again:

       autopkg run --override-dir=<the Windows overrides folder> <the Windows overrides folder>/OneDrive.cimian.recipe

   It prints `Nothing new: ...`.

### 6. When a recipe or a processor changes upstream

The run fails and publishes nothing:

    Failed local trust verification ... contents differ from expected

Look at what changed, then accept it. Never do this automatically:

    autopkg verify-trust-info -vv --override-dir=<the Windows overrides folder> <the Windows overrides folder>/OneDrive.cimian.recipe
    autopkg update-trust-info --override-dir=<the Windows overrides folder> <the Windows overrides folder>/OneDrive.cimian.recipe

### A share that is not mounted

`CimianImporter` stops with `The Cimian repository is not a folder: ... Is the share mounted?` before it reads or writes anything. Mount the share, then run again.

## With the package tool (pcman)

This way needs the owner's package tool, `pcman`, which is **not part of this repository**; it uses `OneDrive.pcman.recipe` and `PcmanImporter` of `../Win-PcmanProcessors/`. Everything below up to "Other facts" is about it. The recipe's `PCMAN_TEMPLATE` is the item's name in the package tool, `onedrive` by default; a person may choose another.

## a. What must exist first

1. **The recipe repository is added to AutoPkg**:

       autopkg repo-add <the URL of the recipe repository>

2. **The settings of the processor, as AutoPkg preferences.** One line each:

       defaults write com.github.autopkg pcman_root -string "<the package tool's folder>"
       defaults write com.github.autopkg pcman_python -string "<the package tool's Python>"

   `pcman_python` is only needed when it is not `<the package tool's folder>/.venv/bin/python3`.

3. **The template item, made once by a first import.** The template's name is the recipe's `PCMAN_TEMPLATE`, `onedrive` by default; a person may choose another name in the override's `Input`. If the package tool's repository has an item of that name already, look at it first: an item of the kind `choco` is not the template. The command, as a proposal that was NOT run, with the installer that the first dry run downloaded:

       pcman import <path of OneDriveSetup.exe> --name onedrive \
           --version <the label that the first dry run prints> \
           --directory <the folder of the item> \
           --install-arguments '/allusers /silent' \
           --architectures x64 \
           --display-name "Microsoft OneDrive" --category <the category of the item> --developer Microsoft \
           --description "<one line about the item>" \
           --icon <the file name of an icon that the repository has> --no-prompt --build

   The file is an `.exe`, so the item's kind is `exe`, and the label must be given: for the file of 2026-12-11 it is `26.213.1101.0009`. The switches `/allusers /silent` are the community Chocolatey package's, as the brief of this recipe gave them (its script was NOT read here); `/allusers` is on Microsoft's page "Install the sync app per-machine", which says that the per-machine install goes under "Program Files (x86)" or "Program Files", depending on the OS architecture, and that OneDrive starts when setup completes; `/silent` is not on that page. **NOT tested on a PC as SYSTEM.** `--architectures x64` is the feed's `amd64` file. `--install-path` is left out: the installed path must be read on one PC after an install, and a wrong path would install again at every run. **If the template is made from the release that is current in the feed, the first run says "Nothing new" (see step c).**

4. **`osslsigncode` on the build machine** (`brew install osslsigncode`): without it every run stops, also a dry run.

## b. Make the override INTO THE WINDOWS OVERRIDES FOLDER

First check that no other recipe has the same name:

    autopkg list-recipes | grep -i OneDrive-Win
    autopkg list-recipes | grep -i OneDrive.pcman

Each name must be listed once, from this repository. (Not run: the lines of the output are not known.) Then make the override:

    autopkg make-override --override-dir=<the Windows overrides folder> OneDrive.pcman

**Open the written file and read `ParentRecipe`: it must be `com.github.serrc-techops.pcman.OneDrive`**; another value means that AutoPkg found another recipe of the same name.

## c. First try: a dry run

    autopkg run -v --override-dir=<the Windows overrides folder> <the Windows overrides folder>/OneDrive.pcman.recipe

**`-v` prints what each processor says about its own work; `-vv` would add every processor's inputs and outputs, `pcman_root` and the repository among them, to the log: keep such a log private.** Expected (not run): the lines of the download recipe's steps, then `WARNING: DRY RUN. Nothing was written, because pcman_dry_run is on. ...` and a table row `onedrive  <the label>  <catalogs>  dry run, nothing written`. If the current version is in the repository already, the line is `Nothing new: ...` instead. That is correct.

## d. Switch a real run on

The hash and the signature steps verify the download, so one line in the override is enough:

    /usr/libexec/PlistBuddy -c 'Add :Input:pcman_dry_run bool false' \
        <the Windows overrides folder>/OneDrive.pcman.recipe
    autopkg verify-trust-info --override-dir=<the Windows overrides folder> <the Windows overrides folder>/OneDrive.pcman.recipe

Without those steps (a copy of the recipe without them) a real run is refused. Then import by hand after a person has checked the file:

    pcman import <the file> --template onedrive --version <the label>

It uses the template, so it makes no second item.

## e. The real run, the catalogs, the second run

1. The real run, by path again:

       autopkg run --override-dir=<the Windows overrides folder> <the Windows overrides folder>/OneDrive.pcman.recipe

   Expected (not run): `Published onedrive ...` and a table row with the result `published`.

2. `pcman versions onedrive` lists the template and the new version.

3. **Build the catalogs: `pcman catalogs`.** Without it no PC sees the new version.

4. The second run, by path again:

       autopkg run --override-dir=<the Windows overrides folder> <the Windows overrides folder>/OneDrive.pcman.recipe

   Expected: `Nothing new: ...`.

## f. When a recipe or a processor changes upstream

The run fails and publishes nothing (`Failed local trust verification ... contents differ from expected`). Look at what changed, then accept it. Never do this automatically:

    autopkg verify-trust-info -vv --override-dir=<the Windows overrides folder> <the Windows overrides folder>/OneDrive.pcman.recipe
    autopkg update-trust-info --override-dir=<the Windows overrides folder> <the Windows overrides folder>/OneDrive.pcman.recipe

## g. A share that is not mounted

The package tool stops before it writes anything. Mount the share, then run again.

## Other facts

- **OneDrive updates itself on the PCs**, through the same feed, so a hosted version sets a floor. What the Cimian client does with a PC that is newer than the hosted version is NOT established here.
- The download is about 150 MB (149628264 bytes on 2026-12-11). The downloader keeps it under the name of the address, `OneDriveSetup.exe`, so the cache holds one file, replaced by each new download.
- The feed's other `update` elements are read here as staged rollouts (part of the PCs). This recipe never takes them; a person who wants a newer version earlier imports it by hand.
- If the feed's shape changes (another host, path, element or attribute), the run stops and names what it found. Read the feed in a browser, then correct the processor.
- The recipe's `NAME` is `OneDrive`, `PCMAN_TEMPLATE` and `CIMIAN_NAME` are `onedrive`. Change them in the override's `Input`, not in the recipe.
- `-p` (a local file instead of the download) skips the download. The hash and the signature steps still check that file, against the feed's hash of the current release.

## Tests

From this folder, no AutoPkg and no network needed:

    python3 -m unittest discover -s tests -t tests

They check how the processor handles the answers written in the tests, among them a real 302 from a local server that the library must not follow (some guards are defence in depth and no test fails without them; the feed in `tests/feed.xml` is a shortened copy of the real feed of 2026-12-11; the hostile feeds are made from it in the tests), that the three recipes are property lists, that every argument is an input that the processors declare, that the hash step and the signature step come right after the end of the check phase and before the version step, that the label is passed as `version` and as `pcman_version`, that this README states no hash in hex, has no `make-override` without `--override-dir` and runs no recipe by its identifier, and that nothing site-specific is in the folder. They also run each importer recipe against a stand-in: the package tool's for the `.pcman.recipe`, a temporary Cimian repository for the `.cimian.recipe` (that one needs PyYAML and is skipped without it).
