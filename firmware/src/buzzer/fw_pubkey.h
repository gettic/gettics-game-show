// Public key that buzzer firmware updates must be signed with (ECDSA P-256, 65-byte uncompressed point 04|X|Y).
//
// NOT SET YET: no real key pair has been made. Until it is, buzzers refuse every update with err "no_key".
// When the key pair is made (a later job, with openssl), ONLY the public key goes here. The PRIVATE key never goes
// into this repo or any project folder: the user keeps it outside the project (e.g. on a USB stick or in a password
// manager), like every other secret. The tests use a clearly fake signature and never a real key.
#pragma once
#include <stdint.h>

static const bool GSB_FW_PUBKEY_SET = false;
static const uint8_t GSB_FW_PUBKEY[65] = {0};
