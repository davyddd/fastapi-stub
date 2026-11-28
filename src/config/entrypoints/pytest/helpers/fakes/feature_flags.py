"""The feature flags in a test process: ddutils' `InMemoryFeatureFlagStorage` behind the application's `feature_flags`.

The application reads its flags through one module-level `FeatureFlags` that every module imports by name; its
storage is swapped once by the test entrypoint, so a test that does not care about a flag never knows, and one that
does writes it the way an admin panel does: `await feature_flags.storage.put(name, FeatureFlagRecord(...))`.
`reset_fake_feature_flags` gives every test an empty storage and an empty cache.
"""

from ddutils.feature_flags import InMemoryFeatureFlagStorage

from config.feature_flags import feature_flags


def reset_fake_feature_flags() -> None:
    """A new empty storage, which also drops the cache: nothing one test set is read by the next."""
    feature_flags.storage = InMemoryFeatureFlagStorage()


def install_fake_feature_flags() -> None:
    """Run once, before the modules under test are imported."""
    reset_fake_feature_flags()
