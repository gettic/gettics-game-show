# PlatformIO pre-script: keep the builder's own folder paths (user name etc.) out of the firmware files.
# Framework code uses __FILE__ (asserts, logs); these flags rewrite those paths to "." at compile time.
Import("env")  # noqa: F821 (provided by PlatformIO)

flags = []
for var in ("$PROJECT_PACKAGES_DIR", "$PROJECT_DIR"):
    path = env.subst(var).replace("\\", "/")  # noqa: F821
    if path:
        flags.append("-fmacro-prefix-map=%s=." % path)
        flags.append("-ffile-prefix-map=%s=." % path)

env.Append(CCFLAGS=flags)  # noqa: F821  (C and C++)
