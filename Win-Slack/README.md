# Win-Slack

A Windows recipe set: Slack for Windows (64-bit), taken as Slack's own MSIX package from Slack's own address, verified by its Authenticode signature, and published as an app package item (kind `msix`).

**Status. Rebuilt on 2026-12-11 for the MSIX. The signature step for a package was added on 2026-12-11 and the recipe has not run under AutoPkg yet.** Nothing of this folder's new chain has run under AutoPkg, nothing was published with it and nothing was installed on a PC with it.

**Why a rebuild.** The folder's earlier recipes downloaded Slack's machine-wide MSI. Slack stopped serving it: on 2026-10-04 the files of the 13 versions from 4.49.81 to 4.52.171 answered 404, and on 2026-12-11 the file of 4.53.304, which Slack's own call still named, answered 404 too. The MSI of 4.48.102 was the last that answered 200. The owner decided to build the pair on Slack's MSIX instead.

**READ on 2026-12-11 (read-only; the file was fetched once to a scratch folder and never executed).**

- Slack's call `https://slack.com/api/desktop.latestRelease?arch=x64&variant=msix` answers JSON with `version` 4.53.304 and `download_url` `https://downloads.slack-edge.com/desktop-releases/windows/x64/4.53.304/Slack.msix`. With `&redirect=true` added, the same call answers `302` with `location` that file, as it does for `variant=msi`; the recipe uses this form. A `HEAD` of the file answered 200, 171839600 bytes, `Last-Modified` 2026-12-03 02:28:46 GMT.
- The manifest inside the file: Identity Name `com.tinyspeck.slackdesktop`, Version `4.53.304.0`, ProcessorArchitecture `x64`, Publisher `CN="Slack Technologies, LLC", O="Slack Technologies, LLC", L=San Francisco, S=California, C=US`; target device family Windows.Desktop, minimum version 10.0.17763.0; no package dependency (no framework item is needed).
- Its signature, read with osslsigncode 2.16: signer CN `Slack Technologies, LLC`, O `Slack Technologies, LLC`, L `San Francisco`, ST `California`, C `US`, no OU; issued by `DigiCert Trusted G4 Code Signing RSA4096 SHA384 2021 CA1`; SHA-256; timestamp 2026-12-03 00:48:39 GMT; the chains of the code signature and of the timestamp end in DigiCert Trusted Root G4 (the pinned root `digicert-trusted-root-g4`).

**Not established.**

- No run under AutoPkg, of any of the three recipes. The shared `AuthenticodeVerifier` was extended to accept an `.msix` on the same day, by another change; this folder was written for that and not run against it.
- No template exists yet for an MSIX of this program. The first import makes it. The package tool's present item for this program is a Chocolatey item of the same name; the first import goes beside it, and what happens to the old item is a person's decision. What the package tool does when the names clash was not read for this folder.
- No install on a PC, through the Cimian client or by hand; no removal.
- Whether Slack's package updates itself between publishes (so that the version the PC reports differs from the item's version), and whether Slack's per-user updater and this machine-wide package fight, was not read.
- What a PC that has an older Slack installed another way (the Chocolatey item, the MSI, a per-user install) keeps after the package is provisioned: not read. The item may need a step that removes the older install first.
- Whether the redirecting address keeps answering a redirect to the file (it is Slack's own call, not a documented download link), and whether Slack keeps serving older MSIX versions: the call names only the newest.

| Recipe | Identifier | What it does |
| --- | --- | --- |
| `Slack-Win.download.recipe` | `com.github.serrc-techops.download.Slack-Win` | Downloads `Slack.msix` from Slack's call for the latest release, then verifies its Authenticode signature (`AuthenticodeVerifier`) |
| `Slack.cimian.recipe` | `com.github.serrc-techops.cimian.Slack` | Parent: the download recipe. Hands the file to `CimianImporter`, which publishes it as a new version of the item into any Cimian repository, or says that nothing is new |
| `Slack.pcman.recipe` | `com.github.serrc-techops.pcman.Slack` | Parent: the download recipe. Hands the file to the package tool (`pcman`), which publishes it as a new version of the template item, or says that nothing is new |

## What protects, and what does not

The download is verified by its signature, not by a hash: Slack publishes no hash for the file. After `EndOfCheckPhase` the step `AuthenticodeVerifier` checks the signature with osslsigncode, that the signer is exactly `Slack Technologies, LLC` (CN and O), `San Francisco`, `California`, `US`, with no OU, that the chains of the signature and of its timestamp end in the pinned root `digicert-trusted-root-g4`, and the CRLs. It then sets `signature_verified` and `signature_sha256`, which the importers accept only for the file they import. No recipe sets a verified flag or an allowance (`pcman_allow_unverified`, `cimian_allow_unverified`) itself. It does not prove that a release that Slack itself signed is harmless, and a new place or name in Slack's next certificate stops the run until a person updates the recipe. osslsigncode and HTTP access to the CRL addresses are needed. The Windows client also checks the signature of an app package when it provisions it; that was not seen.

## Run every override with `--override-dir`

**Give `--override-dir=<the Windows overrides folder>` to every `autopkg run`, `autopkg verify-trust-info` and `autopkg update-trust-info`, together with the override's path. Without it AutoPkg does not treat the file as an override: it skips the trust check with one warning line (`... is missing trust info ... Proceeding...`) and runs the recipe. If that line ever appears in a run of an override, stop: the run was not checked.**

## The inputs a person sets in an override

- Download recipe: `DOWNLOAD_URL`, `DOWNLOAD_FILENAME` and `NAME` have working defaults; nothing needs setting.
- `Slack.cimian`: `CIMIAN_NAME` (default `slack`: the repository's own name of the item), `CIMIAN_SUBDIRECTORY`, `cimian_dry_run` (false for a real run), the preference `CIMIAN_REPO` or the input `cimian_repo`, and `cimian_architecture` (for example `x64`) when the repository has pkginfo files of the item for several architectures.
- `Slack.pcman`: `PCMAN_TEMPLATE` (default `slack`), `pcman_dry_run` (false for a real run), and the preferences `pcman_root` and, when needed, `pcman_python`.

## With any Cimian repository

The recipe is `Slack.cimian.recipe`; its processor `CimianImporter` is in `../Win-SharedProcessors/`. The Cimian client installs an app package itself, with `Add-AppxProvisionedPackage`, and takes no install arguments. The pkginfo has `installer.type: msix` and one `installs` entry `{type: msix, identity_name: com.tinyspeck.slackdesktop, version: <the package's version>}`.

1. Add the recipe repository (`autopkg repo-add <the URL of the recipe repository>`), and set the repository's root: `defaults write com.github.autopkg CIMIAN_REPO -string "<the Cimian repository's root>"` (the folder that has `pkgs/` and `pkgsinfo/`; the share mounted).
2. Check that no other recipe has the same name (`autopkg list-recipes | grep -i Slack`), then make the override:

       autopkg make-override --override-dir=<the Windows overrides folder> Slack.cimian

   Read `ParentRecipe` in the written file: it must be `com.github.serrc-techops.cimian.Slack`.
3. A dry run, by path:

       autopkg run -v --override-dir=<the Windows overrides folder> <the Windows overrides folder>/Slack.cimian.recipe

   The download step downloads the 171 MB package also in a dry run. The first run has no template item of the kind `msix`: the pkginfo is then built from the recipe's `pkginfo` and the inputs, in the catalog `Development`. A repository's older item of the same name that is not an app package (a Chocolatey item) is not a template: a person decides what happens to it. The package's version is its Identity Version (4.53.304.0 on 2026-12-11); the recipe gives no version label.
4. Switch a real run on, only when the dry run is right:

       /usr/libexec/PlistBuddy -c 'Add :Input:cimian_dry_run bool false' \
           <the Windows overrides folder>/Slack.cimian.recipe

5. The real run (by path again), then build the catalogs with Cimian's `makecatalogs` (not done by the importer), then a second run, which says that nothing is new. Install on one test PC through the Cimian client before the PCs get it: that has never been done for this program.
6. When a recipe or a processor changes upstream, the run fails with `Failed local trust verification`: read it with `autopkg verify-trust-info -vv --override-dir=<the Windows overrides folder> <the Windows overrides folder>/Slack.cimian.recipe`, then accept it with `autopkg update-trust-info` and the same options. Never automatically.

## With the package tool (pcman)

The package tool, `pcman`, is not part of this repository; its processor `PcmanImporter` is in `../Win-PcmanProcessors/`. It imports an app package as an item of the kind `msix` and reads the identity name and the version from the package.

- Preferences: `defaults write com.github.autopkg pcman_root -string "<the package tool's folder>"`, and `pcman_python` when its Python is not `<the package tool's folder>/.venv/bin/python3`.
- The template is made once by a first import by hand (the dry run of the recipe keeps the file in the recipe's cache, and stops because the template is not there yet). The command has the form of the package tool's README, NOT run for this program:

      pcman import <the downloaded Slack.msix> --name slack --display-name "Slack" \
          --developer "Slack Technologies" --category <the category> --description <the description> \
          --directory <the folder of the item> --icon <an icon file that the repository has> --no-prompt --build

  There is no `--version` (the package tool takes the Identity Version), no install arguments and no dependency. The name may need to differ from the old Chocolatey item's: a person decides.
- Make the override with `autopkg make-override --override-dir=<the Windows overrides folder> Slack.pcman` (read `ParentRecipe`: `com.github.serrc-techops.pcman.Slack`), run it by path with `--override-dir` and `-v` (a dry run), switch on a real run with `/usr/libexec/PlistBuddy -c 'Add :Input:pcman_dry_run bool false' <the Windows overrides folder>/Slack.pcman.recipe`, run again, build the catalogs, and run a third time: it says that nothing is new.

## Other facts

- The recipe's `NAME` is `Slack` and `PCMAN_TEMPLATE` is `slack`. Change the template name in the override's `Input`, not in the recipe.
- The version is read from the package itself by the importers; the download step reads none.
- If the download answers "not found" or something other than a redirect to the file, Slack changed its call: read it again with `curl -sI` (the `location` header), then correct the recipe.
- A stop at the signature step with a signer message means Slack's certificate changed: compare it with the signer above, and only then change the recipe.
- The share must be mounted before a real run: the importers stop before they read or write anything otherwise.

## Tests

From this folder, no AutoPkg and no network needed:

    python3 -m unittest discover -s tests -t tests

They check that the three files are property lists, the order of the download steps, that every argument is one that the shared processors declare, that the signer fields and the pinned roots are exactly the ones above, that no recipe sets a verified flag or an allowance, that this README says the signature step was added on 2026-12-11 and the recipe has not run under AutoPkg yet, that its commands carry `--override-dir`, and that nothing site-specific is in the folder.
