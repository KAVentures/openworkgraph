# Guided native shadow skill drafting

In the existing native AI shadow skill panel, select or transfer the original
proposal and evidence, expand **Guided human-reviewed skill editor**, and open
the editor. It uses the proposal's exact execution-option indexes and required
tool names. It displays the selected proposed environment, description and
evaluation as unverified text. It never automatically copies a model's claims
into the human-reviewed skill procedure.

Complete the existing skill draft fields: name, description, reviewed
procedure, exact per-tool mappings, independent source verification, held-out
test plan, escalation, rollback and review note. Existing human-entered fields
are retained when opening a compatible JSON draft; missing tool mappings start
blank. Switching options is explicit and clears all fields rather than carrying
potentially incompatible instructions or mappings to another option.

Edits synchronize to the existing editable draft JSON and invalidate any
package preview and confirmation. Editing or loading raw JSON, replacing the
proposal/evidence or transferring another proposal closes the guided form;
reopen it to use the current inputs. Download editable draft JSON to resume
later using the existing draft file loader. This file is not a package,
review receipt or authorization. The existing server-side review, complete
rendered-file preview, explicit shadow confirmation and exact ZIP digest checks
remain authoritative. No model request, installation or deployment is made.

Validation: five local Node tests and isolated Chromium smoke passed for
option parsing, preserved human inputs, blank mappings, unusual tool names,
explicit reset, text rendering and form synchronization. The integrated
browser regression has been extended but not executed locally. Require full
application CI and actual restricted client acceptance before deployment.
