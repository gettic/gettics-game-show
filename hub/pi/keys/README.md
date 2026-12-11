# Update key

`release-public.pem` goes here: the PUBLIC half of the key that signs the box's update files
(ECDSA P-256, `openssl ecparam -name prime256v1 -genkey -noout -out private.pem`, then
`openssl ec -in private.pem -pubout -out release-public.pem`).

- Only the public key is ever in this folder or the repo. The private key stays with the project owner
  (and as a secret in the release workflow), never in the repo.
- A box built without this file refuses every update (it can't check where an update comes from).
- The buzzer firmware is signed with this same key: one ECDSA P-256 key signs both the hub updates and the
  firmware (PROTOCOL.md C2). Its private half is kept only as the secret `GSB_SIGNING_KEY` in the GitHub
  environment `release`, which only `v*` tags may use; only the `sign` job of `.github/workflows/release.yml`
  reads it, on a tag push. It is never in the repo.
