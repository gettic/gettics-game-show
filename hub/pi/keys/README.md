# Update key

`release-public.pem` goes here: the PUBLIC half of the key that signs the box's update files
(ECDSA P-256, `openssl ecparam -name prime256v1 -genkey -noout -out private.pem`, then
`openssl ec -in private.pem -pubout -out release-public.pem`).

- Only the public key is ever in this folder or the repo. The private key stays with the project owner
  (and as a secret in the release workflow), never in the repo.
- A box built without this file refuses every update (it can't check where an update comes from).
- The buzzer firmware uses its own key (PROTOCOL.md C2), handled by the firmware side.
