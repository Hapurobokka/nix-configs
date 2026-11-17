{ stdenv, pam }:
# Synthetic authentication only; this module is never installed by Lucid or
# referenced by the real NixOS PAM policy. No shadow file or real password read.
stdenv.mkDerivation {
  pname = "lucid-lock-test-pam";
  version = "1";
  dontUnpack = true;
  buildInputs = [ pam ];
  buildPhase = ''
    cat > fixture.c <<'EOF'
#include <security/pam_modules.h>
#include <security/pam_ext.h>
#include <string.h>
PAM_EXTERN int pam_sm_authenticate(pam_handle_t *pamh, int flags, int argc, const char **argv) {
    const char *password = NULL;
    int result = pam_get_authtok(pamh, PAM_AUTHTOK, &password, NULL);
    if (result != PAM_SUCCESS) return result;
    return password && strcmp(password, "lucid-test-only") == 0 ? PAM_SUCCESS : PAM_AUTH_ERR;
}
PAM_EXTERN int pam_sm_setcred(pam_handle_t *pamh, int flags, int argc, const char **argv) {
    return PAM_SUCCESS;
}
EOF
    $CC -shared -fPIC fixture.c -lpam -o pam_lucid_test.so
  '';
  installPhase = ''
    mkdir -p "$out/lib/security"
    cp pam_lucid_test.so "$out/lib/security/"
  '';
}
