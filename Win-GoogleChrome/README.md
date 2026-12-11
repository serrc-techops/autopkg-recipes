# Win-GoogleChrome

A Windows recipe pair: Google Chrome, the 64-bit enterprise `.msi`.

**Status. The download is verified by its signature, not by a hash (Google publishes none): the step `AuthenticodeVerifier` checks that the MSI carries a valid, timestamped Authenticode signature of Google LLC (see "What protects, and what does not"), and the importers then accept a real run. The signature step was added on 2026-12-10 and ran under AutoPkg 2.9.0 that day in the package tool's recipe: it verified the download, and the import was published. The Cimian recipe (`GoogleChrome.cimian`) was NOT run with the step, and the version that the run published (159.0.8154.59) was not installed on a PC. Before the step existed the shared importer REFUSED a real run of this recipe, and the rest of this paragraph was written then: where it speaks of an unverified download or of the refusal, it describes the recipe as it was on 2026-10-04. On 2026-10-01 it ran with the real AutoPkg 2.9.0 in a scratch folder up to "Nothing new", against a template of the same version (the download, the dry-run default and the importer ran). In that rehearsal the scratch overrides folder was one of AutoPkg's override folders; on the build machine the Windows overrides folder is not, so every override command here carries `--override-dir`: see the paragraph below. On 2026-10-04, under AutoPkg 2.9.0, the first import (the command of step a.3 below, run with `--no-prompt` and `--build`) made the item `googlechrome` (an MSI item, version `154.0.8037.98` read from the MSI, architectures `x64`) in the package tool's repository, in the catalog `Production`. The first import went beside the Chocolatey item `googlechrome` (version 1.0) without any option of the tool; the Chocolatey item file and its `googlechrome-1.0` pkginfo remain until a person removes them by hand, and `pcman validate` warns that the item has two versions until then. The override of `GoogleChrome.pcman` (`make-override` with `--override-dir`, `ParentRecipe` right, `verify-trust-info` OK, `pcman_dry_run` false) then ran for real and the importer REFUSED the run with `The download was not verified: no step of the recipe set checksum_verified together with the checksum_sha256 of this file. Nothing was published. ...` (exit 70), which is what an unverified download must get; `pcman_allow_unverified` was not set. The override downloaded the file again about ten minutes after the first import, and its hash was the imported file's. The hand-import form `pcman import <file> --template googlechrome --no-prompt --if-new --dry-run` printed `Nothing new: googlechrome <version> exists already ...` with exit 3. `pcman catalogs` ran once for all the new items together (2026-10-04): the tool's configured command ran `makecatalogs` on the repository's server, with exit 0, and wrote the catalogs `All` and `Production`, 106 items each. The generic importer (the way for any Cimian repository) was also run on a scratch copy of the repository, never on the share, against a copy of this item made older there: its pkginfo for this installer was byte for byte the package tool's (the one run that needed `cimian_allow_unverified` had it set in that scratch override only). The silent install is the client's (`/qn /norestart` for an MSI) and was NOT tested on a PC. Still NOT established after those runs: that the MSI installs silently on a PC; any install; that a new release has the same upgrade code as the template.**

| Recipe | Identifier | What it does |
| --- | --- | --- |
| `GoogleChromeEnterpriseX64-Win.download.recipe` | `com.github.serrc-techops.download.GoogleChromeEnterpriseX64-Win` | Downloads the Google Chrome enterprise installer that Google serves at a fixed address (the 64-bit MSI), kept under the file name of the address. Then checks its signature with `AuthenticodeVerifier` |
| `GoogleChrome.cimian.recipe` | `com.github.serrc-techops.cimian.GoogleChrome` | Parent: the download recipe. Hands the file to `CimianImporter`, which publishes it as a new version of the item into any Cimian repository (a copy of the repository's newest pkginfo of the item, with what belongs to the installer file replaced), or says that nothing is new |
| `GoogleChrome.pcman.recipe` | `com.github.serrc-techops.pcman.GoogleChrome` | Parent: the download recipe. Hands the file to the package tool (`pcman`), which publishes it as a new version of the template item, or says that nothing is new |

**Three recipes.** The download recipe is the parent of both of the others. `GoogleChrome.cimian.recipe` is for any Cimian repository: its last step is `CimianImporter`, and no other tool is needed. `GoogleChrome.pcman.recipe` is the package tool's way, with `PcmanImporter`: it is what the `.cimian.recipe` was before the processors were separated from the package tool. The section "With any Cimian repository" comes first below, then "With the package tool (pcman)".

The shared `GoogleChrome-Win64` recipe is not the parent: it needs `7z` at a fixed path, and builds its command from it.

Neither recipe stops on an unchanged download, so an import that failed is tried
again at the next run. The processors are in `../Win-SharedProcessors/` (`CimianImporter` and the checks) and `../Win-PcmanProcessors/` (`PcmanImporter`, for the package tool); see their READMEs.

Below, `pcman` stands for
`<the package tool's folder>/.venv/bin/python3 <the package tool's folder>/bin/pcman`.

## What protects, and what does not

Google publishes no hash for the file. **The download is verified by its signature.** Right
after `EndOfCheckPhase` the shared step `AuthenticodeVerifier` (see `../Win-SharedProcessors/README.md`)
checks the downloaded MSI with `osslsigncode`, and stops the run unless all of this holds:

- the signature covers the content of every stream of the MSI, and through the stream
  `MsiDigitalSignatureEx` (required) the streams' metadata. The compound file around the streams is not
  checked: bytes after the last sector, in the unused part of a sector or in an unused directory entry pass
  (see "An MSI's container is not checked" in the shared README), so the MSI's streams are Google's, but
  not necessarily every byte of the file;
- the certificate that signed has exactly the subject `CN=Google LLC`, `O=Google LLC`, `L=Mountain View`,
  `ST=California`, `C=US`, and no `OU` (compared field by field, exactly; the certificate's other fields, such as
  `serialNumber`, `businessCategory` and the jurisdiction fields, are not compared). When Google's next
  certificate names another place, the step stops the run until a person has looked and changed the recipe:
  that is intended;
- its chain and the chain of its timestamp end in the pinned root `digicert-trusted-root-g4` (DigiCert Trusted
  Root G4);
- the signature has a timestamp that the tool verified, and the CRL of the signing certificate and of
  the timestamp's certificate could be read and does not list them.

The step outputs `signature_verified` and `signature_sha256` (the hash of the MSI), and both importers
accept a real run only when that hash is the hash of the file they import.

**Read on 2026-12-10** from the file that the recipe downloads (`googlechromestandaloneenterprise64.msi`,
177098752 bytes) with `osslsigncode` 2.x, not by the recipe under AutoPkg: the MSI has the stream
`MsiDigitalSignatureEx`; it was signed and timestamped on 2026-12-02 04:51:35 GMT; the signing certificate's
subject is `CN=Google LLC, O=Google LLC, L=Mountain View, ST=California, C=US` with no `OU`; it was issued by
"DigiCert Trusted G4 Code Signing RSA4096 SHA384 2021 CA1", and the chain ends in DigiCert Trusted Root G4; the
timestamp is from "DigiCert SHA256 RSA4096 Timestamp Responder 2026 1" under "DigiCert Trusted G4 TimeStamping
RSA4096 SHA256 2025 CA1", also ending in DigiCert Trusted Root G4. These are facts of that day, not of every
release.

**What the run on 2026-12-10 showed.** Under AutoPkg 2.9.0, in the package tool's recipe, the step printed `AuthenticodeVerifier: Signature verified: <file>, signed by CN=Google LLC, O=Google LLC, L=Mountain View, ST=California, C=US, timestamp <time>; SHA-256 <hash>` in a dry run and in the real run, and the importer accepted the download as verified. The real run published googlechrome 159.0.8154.59 in the catalog `Production` (result `published`).

**What is NOT established.** That the Cimian recipe accepts the file with the step (it was not run with it), and any install of the published version on a PC.

**What the signature does not prove.** That the release is harmless: a bad release that Google itself
signed passes. That Google's key was not stolen before the certificate was revoked. That a certificate
revoked within the last CRL period is caught (the CRL comes over HTTP, and an older one that is still valid can
be handed over). The revocation of the intermediate certificate (only the signing certificate's CRL is read).
That it is the newest release: the step passes any file that Google signed, also an older release served again
at the address. **The step needs `osslsigncode`** (`brew install osslsigncode`) and HTTP access to the CRL
addresses in the certificates; without either it stops the run, also a dry run.

The checks below remain beside the signature:

- **The same product.** The importers refuse an MSI whose upgrade code differs from the template's (the
  generic importer unless the override sets `cimian_allow_product_change`). So another product cannot be
  published under the name of this template.
- **The label.** The recipe gives no version label. For an MSI the importers take the MSI's own ProductVersion
  and the package tool refuses a label that is not the MSI's own version.

Without the signature step, an MSI of the right product with other content (a changed file of the vendor, or a
changed download on the way) would pass both of these.

## Run every override with `--override-dir`

**Give `--override-dir=<the Windows overrides folder>` to every `autopkg run`, `autopkg verify-trust-info` and `autopkg update-trust-info`, together with the override's path. Without it AutoPkg does not treat the file as an override: it skips the trust check with one warning line (`... is missing trust info ... Proceeding...`) and runs the recipe, and a changed processor is not caught. If that line ever appears in a run of an override, stop: the run was not checked.** (Seen with AutoPkg 2.9.0 on 2026-10-01: `verify-trust-info` without the option said "No trust information present" for an override that has it.)

As an alternative the operator may set the AutoPkg preference `FAIL_RECIPES_WITHOUT_TRUST_INFO` to true: then any recipe without verified trust information fails. It is not set on the build machine today, and it would also change how the Mac recipes run, so it is the owner's decision.

## With any Cimian repository

This way needs AutoPkg, `msiinfo` (msitools: `brew install msitools`) for the MSI, and nothing of the owner's: no package tool. It uses `GoogleChrome.cimian.recipe` and the processor `CimianImporter` of `../Win-SharedProcessors/` (its README says how the template is chosen, which keys of the pkginfo are replaced, and what a person completes by hand). PyYAML is needed in the Python that runs AutoPkg; AutoPkg's own Python has it.

An override that was made from this recipe before the recipes were separated from the package tool belongs to the package tool's way: see the paragraph at the start of that section.

**Line numbers.** A file and a line of the Cimian client that this section names (for example `InstallerService.cs:936`) are from `windowsadmins/cimian` at commit `e10498b`, read on 2026-10-04 and not checked against a later version.

**The download of this program is verified by its signature** (see "What protects, and what does not"). `CimianImporter` accepts a real run because the step `AuthenticodeVerifier` set `signature_verified` with the hash of the MSI. Without that step it REFUSES a real run (nothing is published) unless the override sets `cimian_allow_unverified` to true.

### 1. What must exist first

1. **The recipe repository is added to AutoPkg**, so that its folders are in AutoPkg's search directories:

       autopkg repo-add <the URL of the recipe repository>

   This matters because `make-override` (step 2) takes a recipe NAME and refuses a path.

2. **The repository's root, as an AutoPkg preference** (or later in the override):

       defaults write com.github.autopkg CIMIAN_REPO -string "<the Cimian repository's root>"

   The root is the folder that has `pkgs/` and `pkgsinfo/`. Write the value as a string. The share must be mounted;
   `CimianImporter` never makes the root, `pkgs/` or `pkgsinfo/`. The input is named `cimian_repo`; the preference is the one name in upper case.

3. **`osslsigncode` on the build machine** (`brew install osslsigncode`): the step `AuthenticodeVerifier` checks the signature with it, and looks for it only in `/opt/homebrew/bin` and `/usr/local/bin` (not on the `PATH`; no input names another program). Without it every run stops, a dry run too. The step also needs HTTP access to the CRL addresses of the certificates.

4. **`msiinfo` on the PATH of the run** (`brew install msitools`): `CimianImporter` reads the MSI's ProductVersion and its two codes with it, and does not parse an MSI itself. A job that `launchd` starts may have no Homebrew on its `PATH`, so the importer looks in `/opt/homebrew/bin` and `/usr/local/bin` too; the input `cimian_path` changes that list. This recipe cannot run without it: its step passes an empty `version` (so that a release tag is not taken for the MSI's own version), and an argument of a step wins over an override's `Input`, so the label can only come from the MSI. The run stops and names the facts that are missing.

5. **The item.** The item's name is the recipe's input `CIMIAN_NAME`, `googlechrome`. If the repository has an item of that name, its newest pkginfo (by the client's order of versions) is the template: nothing is to be made, and its catalogs, arguments, scripts and checks are carried into the new version. The recipe's `pkginfo` does not change a template: a key that the template lacks is added, a key that the template has with another value keeps the template's, and a NOTE names each (the display name of the recipe does not rename an item that has another). `cimian_pkginfo_wins` set to true in the override lets the recipe's `pkginfo` win instead, for example `pkginfo: {catalogs: [Testing]}` to put new versions into another catalog first. If it has no item of that name, the first real run builds a pkginfo from the recipe's `pkginfo` (the display name) and the inputs, in the catalog `Development`; that pkginfo is then the template of every later version. If the repository has pkginfo files of the item for several architectures, the run stops until the override gives `cimian_architecture` (for example `x64`).

   **For an `.msi` nothing needs completing for a silent install:** the client runs `msiexec /i <file> /qn /norestart` itself and then the arguments of the item (`InstallerService.cs:936-948`), so the recipe gives no silent arguments, and `CimianImporter` writes the install check of an MSI (an `installs` entry of type `msi` with the MSI's codes and version). What the MSI's own properties allow (features, per-user or per-machine) is the template's business: give them as `installer: {args: [...]}` in the override's `pkginfo`. An MSI whose upgrade code is not the template's, or that has none where the template's item had one, is refused (Windows Installer does not upgrade across upgrade codes): `cimian_allow_product_change` set to true in the override allows it, with a WARNING.

### 2. Make the override INTO THE WINDOWS OVERRIDES FOLDER

First check that no other recipe has the same name. AutoPkg takes the first match by name and says nothing about the others:

    autopkg list-recipes | grep -i GoogleChromeEnterpriseX64-Win
    autopkg list-recipes | grep -i GoogleChrome.cimian

Each name must be listed once, from this repository. (Not run: the lines of the output are not known.) Then make the override:

    autopkg make-override --override-dir=<the Windows overrides folder> GoogleChrome.cimian

**Why: without `--override-dir` the override lands in AutoPkg's normal overrides folder, and a nightly script that runs every override there would run it too.** The command takes the recipe's name, `GoogleChrome.cimian`, not a path. It writes `<the Windows overrides folder>/GoogleChrome.cimian.recipe` with the identifier `local.cimian.GoogleChrome` and the trust information of the recipes and the processors. **Open the written file and read `ParentRecipe`: it must be `com.github.serrc-techops.cimian.GoogleChrome`**, the identifier of the recipe that the override was made from (AutoPkg writes the identifier of the recipe it found by that name). Another value means that AutoPkg found another recipe of the same name. The override's `Input` now has `CIMIAN_NAME`, `CIMIAN_SUBDIRECTORY` and `pkginfo`: set `CIMIAN_NAME` to the name of the repository's item if it differs, and `CIMIAN_SUBDIRECTORY` only to put new files in another folder (empty: the folder of the template's installer, else directly under `pkgs/`).

### 3. First try: a dry run

Run the override BY PATH and with `--override-dir` (see above):

    autopkg run --override-dir=<the Windows overrides folder> <the Windows overrides folder>/GoogleChrome.cimian.recipe

**Why by path:** the recipe's name or identifier (`com.github.serrc-techops.cimian.GoogleChrome`) runs the recipe itself, not the override. The recipe itself never leaves the dry run, so the real run of step 5 would never happen.

Expected, also without `-v` (the lines that `CimianImporter` prints, read in its code and tests; NOT seen from a run with AutoPkg; AutoPkg puts the processor's name and a colon before each):

    WARNING: DRY RUN. Nothing was written, because cimian_dry_run is on. Set cimian_dry_run to false in the override for a real run.
    Would write <CIMIAN_NAME> <version>: pkgsinfo/<the item's folder>/<CIMIAN_NAME>-<version>.yaml and pkgs/<the item's folder>/<CIMIAN_NAME>-<version>.msi (<size> bytes).
    Template: <CIMIAN_NAME> <the newest version in the repository> (pkgsinfo/<the item's folder>/...).

followed by the NOTE and WARNING lines about what is carried from the template, and at the end the report row with the result `dry run, nothing written`. The plan itself (the pkginfo's text) is not printed. The repository is unchanged. If the repository has this version already, the line is `Nothing new: <CIMIAN_NAME> <version> is in the repository already (it has this version). Nothing was written.` instead. That is correct. If the repository has no item of this name, the second line is `No template: the pkginfo is built from the inputs.`

If the run stops before this, with an error from the download recipe's steps, nothing was written: read the error, and correct the recipe, never the trust information first.

### 4. Switch a real run on

    /usr/libexec/PlistBuddy -c 'Add :Input:cimian_dry_run bool false' \
        <the Windows overrides folder>/GoogleChrome.cimian.recipe
    autopkg verify-trust-info --override-dir=<the Windows overrides folder> <the Windows overrides folder>/GoogleChrome.cimian.recipe

The trust check still reports OK: a change of the `Input` does not break trust. Do not use `-k cimian_dry_run=false` instead: on the command line it applies to every recipe of that run.

That one line is enough: the signature step verifies the download. **Only when the signature step cannot be used** (for example when Google signs with another certificate and a person has checked the file by hand) may the override also set `cimian_allow_unverified` to true, and then the step must be taken out of a copy of the recipe, because it stops the run first. That is a person's decision, written in the override's `Input`, never in the recipe:

    /usr/libexec/PlistBuddy -c 'Add :Input:cimian_allow_unverified bool true' \
        <the Windows overrides folder>/GoogleChrome.cimian.recipe

With it a run of an unverified download prints `WARNING: published WITHOUT a verified download` and the report row says `published, NOT verified`.

### 5. The real run, the catalogs, the second run

1. The real run, by path again:

       autopkg run --override-dir=<the Windows overrides folder> <the Windows overrides folder>/GoogleChrome.cimian.recipe

   Expected: `Published <CIMIAN_NAME> <version> (pkgsinfo/<the item's folder>/<CIMIAN_NAME>-<version>.yaml). Build the catalogs with makecatalogs.` and a report row with the result `published`. The repository now has the installer under `pkgs/` (copied beside its place, checked against the SHA-256 that was verified, and moved into place), then the pkginfo under `pkgsinfo/`. Neither file replaces another: a file that is there already stops the run. (Where the share does not allow hard links the check and the rename are two steps: do not run two runs of one item at the same time.)

2. **Build the catalogs with Cimian's `makecatalogs`** against the repository (`CimianImporter` does not do it; see Cimian's documentation for how it is run). Without it no PC sees the new version. (Not run.)

3. The second run, by path again:

       autopkg run --override-dir=<the Windows overrides folder> <the Windows overrides folder>/GoogleChrome.cimian.recipe

   It prints `Nothing new: <CIMIAN_NAME> <version> is in the repository already (it has this version). Nothing was written.`

### 6. When a recipe or a processor changes upstream

The run fails and publishes nothing:

    Failed local trust verification ... contents differ from expected

Look at what changed, then accept it. Never do this automatically:

    autopkg verify-trust-info -vv --override-dir=<the Windows overrides folder> <the Windows overrides folder>/GoogleChrome.cimian.recipe
    autopkg update-trust-info --override-dir=<the Windows overrides folder> <the Windows overrides folder>/GoogleChrome.cimian.recipe

### A share that is not mounted

`CimianImporter` stops with `The Cimian repository is not a folder: ... Is the share mounted?` (or, for a folder without `pkgs/` or `pkgsinfo/`, `The Cimian repository is not complete`) before it reads or writes anything. Mount the share, then run again.

## With the package tool (pcman)

This way needs the owner's package tool, `pcman`, which is **not part of this repository**; it uses `GoogleChrome.pcman.recipe` and `PcmanImporter` of `../Win-PcmanProcessors/`. Everything below up to "Other facts" is about it, and its commands name `GoogleChrome.pcman` where this README used to say `GoogleChrome.cimian`. The recipe's `PCMAN_TEMPLATE` is the item's name in the package tool. **An override that was made from the old `GoogleChrome.cimian.recipe` (when that recipe ran the package tool) must be made again from `GoogleChrome.pcman.recipe`:** it has `PCMAN_TEMPLATE` in its `Input`, which the new `GoogleChrome.cimian.recipe` does not read, and once its trust information is accepted again it would run `CimianImporter` instead of the package tool.

## a. What must exist first

1. **The recipe repository is added to AutoPkg**, so that its folders are in
   AutoPkg's search directories:

       autopkg repo-add <the URL of the recipe repository>

   `make-override` (step b) takes a recipe NAME and refuses a path.

2. **The settings of the processor, as AutoPkg preferences.** One line each:

       defaults write com.github.autopkg pcman_root -string "<the package tool's folder>"
       defaults write com.github.autopkg pcman_python -string "<the package tool's Python>"

   `pcman_python` is only needed when it is not `<the package tool's folder>/.venv/bin/python3`.
   Write the values as strings. The repository is not a setting here: the package
   tool's own configuration says where it is. The repository must be reachable
   (the share mounted). For an MSI the package tool needs `msiinfo` (the processor
   looks for it in its default `PATH`, which has the Homebrew folders).

3. **The template item, made once by a first import**, so that its pkginfo and
   installer are in the repository. The template keeps the name of the item that
   it replaces. The command, with a real MSI:

       pcman import <path of the MSI> --name googlechrome \
           --directory <the folder of the item> --architectures x64 \
           --display-name "Google Chrome" --category <the category of the item> --developer Google \
           --description <one sentence about the item> \
           --icon <the file name of an icon that the repository has> --no-prompt --build

   This is the form that ran on 2026-10-04 (it worked as written). There is no `--version`: the package tool takes the MSI's own version
   (`154.0.8037.98` on that day). The install arguments are not given: for an MSI the client runs `msiexec /i <file> /qn /norestart` itself (not tested on a PC). A person changes the template later;
   nothing else does. **If the template is made from the installer that is
   current at the vendor, the first run says "Nothing new" (see step c). To see a
   dry run that would publish, make the template from an older version.**

## b. Make the override INTO THE WINDOWS OVERRIDES FOLDER

First check that no other recipe has the same name. AutoPkg takes the first match
by name and says nothing about the others:

    autopkg list-recipes | grep -i GoogleChromeEnterpriseX64
    autopkg list-recipes | grep -i GoogleChrome.pcman

Each name must be listed once, from this repository. (Not run: the lines of the
output are not known.) Then make the override:

    autopkg make-override --override-dir=<the Windows overrides folder> GoogleChrome.pcman

**Why: without `--override-dir` the override lands in AutoPkg's normal overrides
folder, and a nightly script that runs every override there would run it too.**
The command takes the recipe's name, `GoogleChrome.pcman`, not a path. Expected: it
writes `<the Windows overrides folder>/GoogleChrome.pcman.recipe` with the identifier
`local.pcman.GoogleChrome` and the trust information of the two recipes and of the
one processor that is not part of AutoPkg itself (`PcmanImporter`). **Open the written file and read
`ParentRecipe`: it must be `com.github.serrc-techops.pcman.GoogleChrome`**, the identifier of the recipe that the override was made from (AutoPkg writes the identifier of the recipe it found by that name). Another value
means that AutoPkg found another recipe of the same name.

## c. First try: a dry run

Run the override BY PATH and with `--override-dir` (see above):

    autopkg run --override-dir=<the Windows overrides folder> <the Windows overrides folder>/GoogleChrome.pcman.recipe

**Why by path:** the recipe's name or identifier
(`com.github.serrc-techops.pcman.GoogleChrome`) runs the recipe itself, not the
override. The recipe itself never leaves the dry run, so the real run of step e
would never happen.

Expected, also without `-v`, when the current version is not yet in the
repository (the lines of the 7-Zip rehearsal, with this program's name, and without its `NOT verified` line and
ending, which a download that no step verified got; with the signature step they are read in the code and
the tests; the lines listed here were not seen from a run, and the step's own line was seen on 2026-12-10; the version is the MSI's own):

    WARNING: DRY RUN. Nothing was written, because pcman_dry_run is on. ...
    Dry run: the package tool wrote nothing (pcman_dry_run is on):
    Name   Version  Catalogs    Result
    googlechrome   154.0.8037.98  Production  dry run, nothing written

The plan itself is not printed. The repository is unchanged. If the current
version is in the repository already (the template was made from it), the line is
`Nothing new: ... is in the repository already. Nothing was written.` instead.
That is correct.

## d. Switch a real run on

The signature step verifies the download, so one line in the override is enough:

    /usr/libexec/PlistBuddy -c 'Add :Input:pcman_dry_run bool false' \
        <the Windows overrides folder>/GoogleChrome.pcman.recipe
    autopkg verify-trust-info --override-dir=<the Windows overrides folder> <the Windows overrides folder>/GoogleChrome.pcman.recipe

A change of the `Input` does not break trust (rehearsed with 7-Zip). Do not use `-k`
instead: on the command line it applies to every recipe of that run.

**Without the signature step** (a copy of the recipe without it, for example when Google
signs with another certificate) a real run is refused, because no step verified the file:

    The download was not verified: no step of the recipe set checksum_verified together
    with the checksum_sha256 of this file, or signature_verified together with the
    signature_sha256 of this file. Nothing was published. Publish by hand after checking
    the file, or set pcman_allow_unverified to true in the override.

Then import by hand after a person has checked the file (`pcman import <the file> --template googlechrome`;
no `--version` for an MSI, the package tool takes the MSI's own version; then `pcman catalogs`, step e.3 below),
or, when a person has decided to accept an unverified download, the override allows it. Both lines are needed:

    /usr/libexec/PlistBuddy -c 'Add :Input:pcman_dry_run bool false' \
        <the Windows overrides folder>/GoogleChrome.pcman.recipe
    /usr/libexec/PlistBuddy -c 'Add :Input:pcman_allow_unverified bool true' \
        <the Windows overrides folder>/GoogleChrome.pcman.recipe

A run then prints `WARNING: published WITHOUT a verified download ...` at any
verbosity, and the report's row says `published, NOT verified`.

## e. The real run, the catalogs, the second run

1. The real run, by path again:

       autopkg run --override-dir=<the Windows overrides folder> <the Windows overrides folder>/GoogleChrome.pcman.recipe

   Expected (seen on 2026-12-10 in the package tool's recipe with the signature step, which published googlechrome 159.0.8154.59 with the result `published`; the lines are read here from the code and the tests): `Published googlechrome ...` and the table

       The following versions were published by the package tool:
       Name   Version  Catalogs    Result
       googlechrome   154.0.8037.98  Production  published

   The repository then has the MSI under `pkgs/` and its pkginfo under
   `pkgsinfo/`. The item file of the template is not changed.

2. `pcman versions googlechrome` lists the template and the new version.

3. **Build the catalogs: `pcman catalogs`.** Without it no PC sees the new
   version.

4. The second run, by path again:

       autopkg run --override-dir=<the Windows overrides folder> <the Windows overrides folder>/GoogleChrome.pcman.recipe

   Expected: `Nothing new: ... is in the repository already. Nothing was
   written.` and `Nothing downloaded, packaged or imported.` (On 2026-10-04 the first run of a fresh override printed the line `Nothing new: ...` after it had downloaded the file again, because a new override gets a new cache folder; `Nothing downloaded, packaged or imported.` was not seen in that run, and is the line of a later run of the same override.)

## f. When a recipe or a processor changes upstream

The run fails and publishes nothing:

    Failed local trust verification ... contents differ from expected

Look at what changed, then accept it. Never do this automatically:

    autopkg verify-trust-info -vv --override-dir=<the Windows overrides folder> <the Windows overrides folder>/GoogleChrome.pcman.recipe
    autopkg update-trust-info --override-dir=<the Windows overrides folder> <the Windows overrides folder>/GoogleChrome.pcman.recipe

## g. A share that is not mounted

With an empty folder as the repository the 7-Zip recipe failed (exit code 70)
with the tool's line:

    the repository does not hold the pkginfo of the template ...: is the share mounted, and was the template built?

Nothing was written. Mount the share, then run again.

## Other facts

- A run prints at any verbosity: the dry-run warning, "Nothing new", "Published",
  and the tool's NOTE and WARNING lines. `-vv` also prints `pcman_root` and the
  repository: keep that log private.
- Google replaces the file at the same address without a new address. AutoPkg
  asks the server whether the file changed. The package tool decides by the file's
  hash and the MSI's version.
- The MSI's own ProductVersion has four numbers and reads like the browser's version
  (from the installer facts read on 2026-10-01). Google's version service is no
  cross-check for this file: it showed another release on the same day.
- The file is about 170 MB. The copy to the share is the slowest step. The
  processor waits 30 minutes by default (`pcman_timeout`).
- No `blocking_applications` is set, by decision. A new Chrome version goes into its
  own folder and takes effect when the browser is started again (knowledge of the
  installer, not checked in a source).
- The recipe's `NAME` is `GoogleChrome` and `PCMAN_TEMPLATE` is `googlechrome`. Change
  the template name in the override's `Input` (`PCMAN_TEMPLATE`), not in the recipe.
- `-p` (a local file instead of the download) skips the download. The signature step
  still checks the file that is named, and stops the run when it cannot.

## Tests

From this folder, no AutoPkg and no network needed:

    python3 -m unittest discover -s tests -t tests

They check that the three recipes are property lists, that the download recipe has the step
`AuthenticodeVerifier` after `EndOfCheckPhase`, on the downloaded file, with Google's fields and the
pinned root, that the Description of every recipe and the top of this README say that the download is
verified by its signature and what that does not prove, that the status line says in one sentence that the
step ran under AutoPkg in the package tool's recipe, and in one that the Cimian recipe did not, that this README states no hash, that every argument is an input that the
shared processor declares, that no recipe sets `pcman_version` for an MSI or a verified flag or an
allowance itself, that this README has no `make-override` without `--override-dir` and runs no recipe by its
identifier, and that nothing site-specific is in the folder.

The tests of this folder also read the `.cimian.recipe` (its last step is `CimianImporter`, its inputs are the ones above, and nothing of the package tool is in it), the `.pcman.recipe` (what the `.cimian.recipe` was before: the same inputs, with the processor `PcmanProcessors/PcmanImporter`), and run each against a stand-in: the package tool's for the one, a temporary Cimian repository for the other (that one needs PyYAML and is skipped without it).
