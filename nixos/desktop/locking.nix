{ ... }:
{
  # A screen locker authenticates the current user; it must not start a login
  # session or inherit the shell's optional fingerprint/token authentication.
  security.pam.services.lucid-lock = {
    unixAuth = true;
    allowNullPassword = false;
    startSession = false;
    fprintAuth = false;
    p11Auth = false;
    u2f.enable = false;
    yubicoAuth = false;
    sshAgentAuth = false;
    usshAuth = false;
  };
}
