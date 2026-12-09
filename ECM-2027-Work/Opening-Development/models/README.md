# Opening action-head update

This is a small fitted weight update for the organizer's checkpoint 40000. The base model remains a separate download. The update uses three corrected opening demonstrations and selects its regularization and strength on a separate demonstration. See the [source manifest](../demonstration-sources.json) and [validation log](../tools/action-head-validation.txt).

Pass the update file as `--opening-head` to the ACT client and use `--ensemble-window 15` at 30 policy queries per simulated second. The loader verifies the SHA-256 of the official base checkpoint before applying the update.
