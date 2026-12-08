import os
import os.path
import tempfile
from io import StringIO
from unittest import mock
import sys

import pytest

from buildozer.targets.android import TargetAndroid
from tests.targets.utils import (
    init_buildozer,
    patch_buildops_checkbin,
    patch_buildops_cmd,
    patch_buildops_file_exists,
)


def patch_buildops_cmd_expect():
    return mock.patch("buildozer.buildops.cmd_expect")


def patch_buildops_download():
    return mock.patch("buildozer.buildops.download")


def patch_buildops_file_extract():
    return mock.patch("buildozer.buildops.file_extract")


def patch_os_isfile():
    return mock.patch("os.path.isfile")


def patch_target_android(method):
    return mock.patch(
        "buildozer.targets.android.TargetAndroid.{method}".format(method=method)
    )


def patch_platform(platform):
    return mock.patch("buildozer.targets.android.platform", platform)


def init_target(temp_dir, options=None):
    buildozer = init_buildozer(temp_dir, "android", options)
    return TargetAndroid(buildozer)


def call_build_package(target_android):
    """
    Call the build_package() method of the tested TargetAndroid instance,
    patching the functions that would otherwise produce side-effects.

    Return the mocked execute_build_package() method of the TargetAndroid
    instance so that tests can easily check which command-line arguments
    would be passed on to python-for-android's toolchain.
    """
    buildozer = target_android.buildozer
    expected_dist_dir = (
        '{buildozer_dir}/android/platform/build-arm64-v8a_armeabi-v7a/dists/myapp'.format(
        buildozer_dir=buildozer.buildozer_dir)
    )

    with patch_target_android('_update_libraries_references') as m_update_libraries_references, \
         patch_target_android('_generate_whitelist') as m_generate_whitelist, \
         mock.patch('buildozer.targets.android.TargetAndroid.execute_build_package') as m_execute_build_package, \
         mock.patch('buildozer.targets.android.buildops.file_copy') as m_copyfile, \
         mock.patch('buildozer.targets.android.os.listdir') as m_listdir:
        m_listdir.return_value = ['30.0.0-rc2']
        target_android.build_package()

    assert m_listdir.call_count == 1
    assert m_update_libraries_references.call_args_list == [
        mock.call(expected_dist_dir)
    ]
    assert m_generate_whitelist.call_args_list == [mock.call(expected_dist_dir)]
    assert m_copyfile.call_args_list == [
        mock.call(
            '{expected_dist_dir}/bin/MyApplication-0.1-debug.apk'.format(
                expected_dist_dir=expected_dist_dir
            ),
            '{bin_dir}/myapp-0.1-arm64-v8a_armeabi-v7a-debug.apk'.format(bin_dir=buildozer.bin_dir),
        )
    ]
    return m_execute_build_package


class TestTargetAndroid:

    def setup_method(self):
        """
        Create a temporary directory that will contain the spec file and will
        serve as the root_dir.
        """
        self.temp_dir = tempfile.TemporaryDirectory()

    def tear_method(self):
        """
        Remove the temporary directory created in self.setup_method.
        """
        self.temp_dir.cleanup()

    def test_init(self):
        """Tests init defaults."""
        target_android = init_target(self.temp_dir)
        buildozer = target_android.buildozer
        assert target_android._archs == ["arm64-v8a", "armeabi-v7a"]
        assert target_android._build_dir.endswith(
            ".buildozer/android/platform/build-arm64-v8a_armeabi-v7a"
        )
        assert target_android._p4a_bootstrap == "sdl2"
        assert target_android._p4a_cmd == [sys.executable or 'python', "-m", "pythonforandroid.toolchain"]
        assert target_android.build_mode == "debug"
        assert target_android.extra_p4a_args == [
            "--color=always",
            f"--storage-dir={buildozer.buildozer_dir}/android/platform/build-arm64-v8a_armeabi-v7a",
            "--ndk-api=24",
            "--ignore-setup-py",
            "--debug",
        ]
        assert target_android.platform_update is False

    def test_init_positional_buildozer(self):
        """Positional `buildozer` argument is required."""
        with pytest.raises(TypeError) as ex_info:
            TargetAndroid()
        assert ex_info.value.args[-1].endswith("__init__() missing 1 required positional argument: 'buildozer'")

    def test_sdkmanager(self):
        """Tests the _sdkmanager() method."""
        target_android = init_target(self.temp_dir)
        kwargs = {}
        with patch_buildops_cmd() as m_cmd, patch_buildops_cmd_expect() as m_cmd_expect, patch_os_isfile() as m_isfile:
            m_isfile.return_value = True
            m_cmd.return_value = "Some value"
            assert target_android._sdkmanager(**kwargs) == "Some value"
        assert m_cmd.call_count == 1
        assert m_cmd_expect.call_count == 0
        assert m_isfile.call_count == 1
        kwargs = {"return_child": True}
        with patch_buildops_cmd() as m_cmd, patch_buildops_cmd_expect() as m_cmd_expect, patch_os_isfile() as m_isfile:
            m_isfile.return_value = True
            m_cmd_expect.return_value = "Some value"
            assert target_android._sdkmanager(**kwargs) == "Some value"
        assert m_cmd.call_count == 0
        assert m_cmd_expect.call_count == 1
        assert m_isfile.call_count == 1

    def test_check_requirements(self):
        """Basic tests for the check_requirements() method."""
        target_android = init_target(self.temp_dir)
        buildozer = target_android.buildozer
        assert not hasattr(target_android, "adb_executable")
        assert not hasattr(target_android, "adb_args")
        assert not hasattr(target_android, "javac_cmd")
        assert "PATH" in buildozer.environ
        with patch_buildops_checkbin() as m_checkbin:
            target_android.check_requirements()
        assert m_checkbin.call_args_list == [
            mock.call("Git (git)", "git"),
            mock.call("Cython (cython)", "cython"),
            mock.call("Java compiler (javac)", "javac"),
            mock.call("Java keytool (keytool)", "keytool"),
        ]
        assert target_android.adb_executable.endswith(".buildozer/android/platform/android-sdk/platform-tools/adb")
        assert target_android.adb_args == []
        assert target_android.javac_cmd == "javac"
        assert target_android.keytool_cmd == "keytool"
        assert buildozer.environ["PATH"].startswith(
            os.path.join(
                target_android.apache_ant_dir, "bin")
        )

    def test_check_configuration_tokens(self):
        """Basic tests for the check_configuration_tokens() method."""
        target_android = init_target(self.temp_dir)
        with mock.patch(
            "buildozer.targets.android.Target.check_configuration_tokens"
        ) as m_check_configuration_tokens:
            target_android.check_configuration_tokens()
        assert m_check_configuration_tokens.call_args_list == [mock.call()]

    @pytest.mark.parametrize("platform", ["linux", "darwin"])
    def test_install_android_sdk(self, platform):
        """Basic tests for the _install_android_sdk() method."""
        target_android = init_target(self.temp_dir)
        with patch_buildops_file_exists() as m_file_exists, patch_buildops_download() as m_download:
            m_file_exists.return_value = True
            sdk_dir = target_android._install_android_sdk()
        assert m_file_exists.call_args_list == [
            mock.call(target_android.android_sdk_dir)
        ]
        assert m_download.call_args_list == []
        assert sdk_dir.endswith(".buildozer/android/platform/android-sdk")
        with patch_buildops_file_exists() as m_file_exists, \
                patch_buildops_download() as m_download, \
                patch_buildops_file_extract() as m_file_extract, \
                patch_platform(platform):
            m_file_exists.return_value = False
            sdk_dir = target_android._install_android_sdk()
        assert m_file_exists.call_args_list == [
            mock.call(target_android.android_sdk_dir)
        ]
        platform_map = {"linux": "linux", "darwin": "mac"}
        platform = platform_map[platform]
        archive = "commandlinetools-{platform}-6514223_latest.zip".format(platform=platform)
        assert m_download.call_args_list == [
            mock.call(
                "https://dl.google.com/android/repository/",
                archive,
                cwd=mock.ANY,
            )
        ]
        assert m_file_extract.call_args_list == [
            mock.call(archive, cwd=mock.ANY, env=mock.ANY)]
        assert sdk_dir.endswith(".buildozer/android/platform/android-sdk")

    def test_build_package(self):
        """Basic tests for the build_package() method."""
        target_android = init_target(self.temp_dir)
        buildozer = target_android.buildozer
        m_execute_build_package = call_build_package(target_android)
        assert m_execute_build_package.call_args_list == [
            mock.call(
                [
                    ("--name", "My Application"),
                    ("--version", "0.1"),
                    ("--package", "org.test.myapp"),
                    ("--minsdk", "24"),
                    ("--ndk-api", "24"),
                    ("--private", "{buildozer_dir}/android/app".format(buildozer_dir=buildozer.buildozer_dir)),
                    ("--android-entrypoint", "org.kivy.android.PythonActivity"),
                    ("--android-apptheme", "@android:style/Theme.NoTitleBar"),
                    ("--orientation", "portrait"),
                    ("--window",),
                    ('--enable-androidx',),
                    ("debug",),
                ]
            )
        ]

    def test_execute_build_package__debug__apk(self):
        """Basic tests for the execute_build_package() method. (in debug mode)"""
        target_android = init_target(self.temp_dir)
        buildozer = target_android.buildozer
        with patch_target_android("_p4a") as m__p4a:
            target = TargetAndroid(buildozer)
            target.execute_build_package([("debug",)])
        assert m__p4a.call_args_list == [
            mock.call([
                "apk",
                "--bootstrap",
                "sdl2",
                "--dist_name",
                "myapp",
                "--copy-libs",
                "--arch",
                "arm64-v8a",
                "--arch",
                "armeabi-v7a"
            ], env=mock.ANY)
        ]

    def test_execute_build_package__release__apk(self):
        """Basic tests for the execute_build_package() method. (in apk release mode)"""
        target_android = init_target(self.temp_dir)
        buildozer = target_android.buildozer
        with patch_target_android("_p4a") as m__p4a:
            target = TargetAndroid(buildozer)
            target.execute_build_package([("release",)])
        assert m__p4a.call_args_list == [
            mock.call([
                "apk",
                "--bootstrap",
                "sdl2",
                "--dist_name",
                "myapp",
                "--release",
                "--copy-libs",
                "--arch",
                "arm64-v8a",
                "--arch",
                "armeabi-v7a"
            ], env=mock.ANY)
        ]

    def test_execute_build_package__release__aab(self):
        """Basic tests for the execute_build_package() method. (in aab release mode)"""
        target_android = init_target(self.temp_dir)
        buildozer = target_android.buildozer
        with patch_target_android("_p4a") as m__p4a:
            target = TargetAndroid(buildozer)
            target.artifact_format = "aab"
            target.execute_build_package([("release",)])
        assert m__p4a.call_args_list == [
            mock.call([
                "aab",
                "--bootstrap",
                "sdl2",
                "--dist_name",
                "myapp",
                "--release",
                "--copy-libs",
                "--arch",
                "arm64-v8a",
                "--arch",
                "armeabi-v7a",
            ], env=mock.ANY)
        ]

    def test_numeric_version(self):
        """The `android.numeric_version` config should be passed to `build_package()`."""
        target_android = init_target(self.temp_dir, {
            "android.numeric_version": "1234"
        })
        buildozer = target_android.buildozer
        m_execute_build_package = call_build_package(target_android)
        assert m_execute_build_package.call_args_list == [
            mock.call(
                [
                    ("--name", "My Application"),
                    ("--version", "0.1"),
                    ("--package", "org.test.myapp"),
                    ("--minsdk", "24"),
                    ("--ndk-api", "24"),
                    ("--private", "{buildozer_dir}/android/app".format(buildozer_dir=buildozer.buildozer_dir)),
                    ("--android-entrypoint", "org.kivy.android.PythonActivity"),
                    ("--android-apptheme", "@android:style/Theme.NoTitleBar"),
                    ("--orientation", "portrait"),
                    ("--window",),
                    ('--enable-androidx',),
                    ("--numeric-version", "1234"),
                    ("debug",),
                ]
            )
        ]

    def test_build_package_intent_filters(self):
        """
        The build_package() method should honour the manifest.intent_filters
        config option.
        """
        filters_path = os.path.join(self.temp_dir.name, 'filters.xml')

        with open(filters_path, 'w') as f:
            f.write('<?xml version="1.0" encoding="utf-8"?>')

        target_android = init_target(self.temp_dir, {
            'android.manifest.intent_filters': 'filters.xml'
        })
        buildozer = target_android.buildozer
        m_execute_build_package = call_build_package(target_android)

        assert m_execute_build_package.call_args_list == [
            mock.call(
                [
                    ('--name', "My Application"),
                    ('--version', '0.1'),
                    ('--package', 'org.test.myapp'),
                    ('--minsdk', '24'),
                    ('--ndk-api', '24'),
                    ('--private', '{buildozer_dir}/android/app'.format(buildozer_dir=buildozer.buildozer_dir)),
                    ('--android-entrypoint', 'org.kivy.android.PythonActivity'),
                    ('--android-apptheme', '@android:style/Theme.NoTitleBar'),
                    ('--orientation', 'portrait'),
                    ('--window',),
                    ('--enable-androidx',),
                    ('--intent-filters', os.path.realpath(filters_path)),
                    ('debug',),
                ]
            )
        ]

    def test_allow_backup(self):
        """The `android.allow_backup` config should be passed to `build_package()`."""
        target_android = init_target(self.temp_dir, {
            "android.allow_backup": "false"
        })
        buildozer = target_android.buildozer
        m_execute_build_package = call_build_package(target_android)
        assert m_execute_build_package.call_args_list == [
            mock.call(
                [
                    ("--name", "My Application"),
                    ("--version", "0.1"),
                    ("--package", "org.test.myapp"),
                    ("--minsdk", "24"),
                    ("--ndk-api", "24"),
                    ("--private", "{buildozer_dir}/android/app".format(buildozer_dir=buildozer.buildozer_dir)),
                    ("--android-entrypoint", "org.kivy.android.PythonActivity"),
                    ("--android-apptheme", "@android:style/Theme.NoTitleBar"),
                    ("--orientation", "portrait"),
                    ("--window",),
                    ('--enable-androidx',),
                    ("--allow-backup", "false"),
                    ("debug",),
                ]
            )
        ]

    def test_backup_rules(self):
        """The `android.backup_rules` config should be passed to `build_package()`."""
        target_android = init_target(self.temp_dir, {
            "android.backup_rules": "backup_rules.xml"
        })
        buildozer = target_android.buildozer
        m_execute_build_package = call_build_package(target_android)
        assert m_execute_build_package.call_args_list == [
            mock.call(
                [
                    ("--name", "My Application"),
                    ("--version", "0.1"),
                    ("--package", "org.test.myapp"),
                    ("--minsdk", "24"),
                    ("--ndk-api", "24"),
                    ("--private", "{buildozer_dir}/android/app".format(buildozer_dir=buildozer.buildozer_dir)),
                    ("--android-entrypoint", "org.kivy.android.PythonActivity"),
                    ("--android-apptheme", "@android:style/Theme.NoTitleBar"),
                    ("--orientation", "portrait"),
                    ("--window",),
                    ('--enable-androidx',),
                    ("--backup-rules", "{root_dir}/backup_rules.xml".format(root_dir=buildozer.root_dir)),
                    ("debug",),
                ]
            )
        ]

    def test_install_platform_p4a_clone_url(self):
        """The `p4a.url` config should be used for cloning p4a before the `p4a.fork` option."""
        target_android = init_target(self.temp_dir, {
            'p4a.url': 'https://custom-p4a-url/p4a.git',
            'p4a.fork': 'myfork',
        })

        with patch_buildops_cmd() as m_cmd, mock.patch('buildozer.targets.android.open') as m_open:
            m_open.return_value = StringIO('install_reqs = []')  # to stub setup.py parsing
            target_android._install_p4a()

        assert mock.call(
            ["git", "clone", "-b", "master", "--single-branch", "https://custom-p4a-url/p4a.git", "python-for-android"],
            cwd=mock.ANY,
            env=mock.ANY) in m_cmd.call_args_list

    def test_install_platform_p4a_clone_fork(self):
        """The `p4a.fork` config should be used for cloning p4a."""
        target_android = init_target(self.temp_dir, {
            'p4a.fork': 'fork'
        })

        with patch_buildops_cmd() as m_cmd, mock.patch('buildozer.targets.android.open') as m_open:
            m_open.return_value = StringIO('install_reqs = []')  # to stub setup.py parsing
            target_android._install_p4a()

        assert mock.call(
            ["git", "clone", "-b", "master", "--single-branch", "https://github.com/fork/python-for-android.git", "python-for-android"],
            cwd=mock.ANY,
            env=mock.ANY) in m_cmd.call_args_list

    def test_install_platform_p4a_clone_default(self):
        """The default URL should be used for cloning p4a if no config options `p4a.url` and `p4a.fork` are set."""
        target_android = init_target(self.temp_dir)

        with patch_buildops_cmd() as m_cmd, mock.patch('buildozer.targets.android.open') as m_open:
            m_open.return_value = StringIO('install_reqs = []')  # to stub setup.py parsing
            target_android._install_p4a()

        assert mock.call(
            ["git", "clone", "-b", "master", "--single-branch", "https://github.com/kivy/python-for-android.git", "python-for-android"],
            cwd=mock.ANY,
            env=mock.ANY) in m_cmd.call_args_list

    def test_orientation(self):
        target_android = init_target(self.temp_dir, {
            "orientation": "portrait,portrait-reverse"
        })
        buildozer = target_android.buildozer
        m_execute_build_package = call_build_package(target_android)
        assert m_execute_build_package.call_args_list == [
            mock.call(
                [
                    ("--name", "My Application"),
                    ("--version", "0.1"),
                    ("--package", "org.test.myapp"),
                    ("--minsdk", "24"),
                    ("--ndk-api", "24"),
                    ("--private", "{buildozer_dir}/android/app".format(buildozer_dir=buildozer.buildozer_dir)),
                    ("--android-entrypoint", "org.kivy.android.PythonActivity"),
                    ("--android-apptheme", "@android:style/Theme.NoTitleBar"),
                    ("--orientation", "portrait"),
                    ("--orientation", "portrait-reverse"),
                    ("--window",),
                    ('--enable-androidx',),
                    ("debug",),
                ]
            )
        ]

    def test_manifest_orientation(self):
        target_android = init_target(self.temp_dir, {
            "android.manifest.orientation": "fullSensor"
        })
        buildozer = target_android.buildozer
        m_execute_build_package = call_build_package(target_android)
        assert m_execute_build_package.call_args_list == [
            mock.call(
                [
                    ("--name", "My Application"),
                    ("--version", "0.1"),
                    ("--package", "org.test.myapp"),
                    ("--minsdk", "24"),
                    ("--ndk-api", "24"),
                    ("--private", "{buildozer_dir}/android/app".format(buildozer_dir=buildozer.buildozer_dir)),
                    ("--android-entrypoint", "org.kivy.android.PythonActivity"),
                    ("--android-apptheme", "@android:style/Theme.NoTitleBar"),
                    ("--orientation", "portrait"),
                    ("--window",),
                    ('--enable-androidx',),
                    ("--manifest-orientation", "fullSensor"),
                    ("debug",),
                ]
            )
        ]

    def call_install_android_packages(self, available_build_tools):
        """
        Call _install_android_packages() on a fresh SDK (no build-tools
        installed) where `sdkmanager --list` offers `available_build_tools`.
        Return the mocked _android_update_sdk() method.
        """
        sdk_dir = os.path.join(self.temp_dir.name, "android-sdk")
        target_android = init_target(self.temp_dir, {"android.sdk_path": sdk_dir})
        target_android.buildozer.state = mock.MagicMock()
        sdkmanager_list = "\n".join(
            [
                "Available Packages:",
                "  Path | Version | Description",
                "  ------- | ------- | -------",
            ]
            + [
                "  build-tools;{v} | {v} | Android SDK Build-Tools".format(v=v)
                for v in available_build_tools
            ]
        )
        with patch_target_android("_sdkmanager") as m_sdkmanager, \
                patch_target_android("_android_update_sdk") as m_android_update_sdk, \
                patch_target_android("_check_aidl"), \
                patch_buildops_file_exists() as m_file_exists:
            m_sdkmanager.return_value = (sdkmanager_list, "", 0)
            m_file_exists.return_value = True
            target_android._install_android_packages()
        return m_android_update_sdk

    def test_install_android_packages_skips_prerelease_build_tools(self):
        """
        A pre-release (e.g. build-tools;38.0.0-rc1) must not be picked over
        the latest stable build-tools: its normalized version (38.0.0rc1) is
        not a valid sdkmanager package id, so nothing gets installed.
        """
        m_android_update_sdk = self.call_install_android_packages(
            ["36.1.0", "37.0.0-rc2", "37.0.0", "38.0.0-rc1"]
        )
        assert m_android_update_sdk.call_args_list == [
            mock.call("platform-tools"),
            mock.call("--update"),
            mock.call("build-tools;37.0.0"),
        ]

    def test_check_aidl_skips_prerelease_build_tools(self):
        """
        With a stable and a pre-release build-tools folder installed, aidl is
        looked up in the stable one: the pre-release folder (38.0.0-rc1) does
        not match its normalized version (38.0.0rc1).
        """
        sdk_dir = os.path.join(self.temp_dir.name, "android-sdk")
        for folder in ["37.0.0", "38.0.0-rc1"]:
            os.makedirs(os.path.join(sdk_dir, "build-tools", folder))
        target_android = init_target(self.temp_dir, {"android.sdk_path": sdk_dir})
        with patch_buildops_checkbin() as m_checkbin, patch_buildops_cmd() as m_cmd:
            m_cmd.return_value.return_code = 1
            target_android._check_aidl(None)
        aidl_cmd = os.path.join(
            os.path.realpath(sdk_dir), "build-tools", "37.0.0", "aidl")
        assert m_checkbin.call_args_list == [mock.call("Aidl", aidl_cmd)]
