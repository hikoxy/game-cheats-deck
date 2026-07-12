import pytest

from game_cheats_deck.launch_options import (
    LaunchOptionsConflictError,
    bind_trainer_launch_options,
    unbind_trainer_launch_options,
)


def test_unbind_preserves_unrelated_environment_precommands_and_post_flags():
    current = (
        'MANGOHUD=1 PROTON_REMOTE_DEBUG_CMD="\'/home/deck/trainers/game.exe\'" '
        'PRESSURE_VESSEL_FILESYSTEMS_RW="/home/deck/trainers" gamemoderun %command% --foo bar -novid'
    )

    assert unbind_trainer_launch_options(current, "/home/deck/trainers/game.exe") == "MANGOHUD=1 gamemoderun %command% --foo bar -novid"


def test_unbind_is_idempotent_and_empty_only_when_nothing_remains():
    trainer_only = (
        'PROTON_REMOTE_DEBUG_CMD="\'/home/deck/trainers/game.exe\'" '
        'PRESSURE_VESSEL_FILESYSTEMS_RW="/home/deck/trainers" %command%'
    )

    assert unbind_trainer_launch_options(trainer_only, "/home/deck/trainers/game.exe") == ""
    with pytest.raises(LaunchOptionsConflictError):
        unbind_trainer_launch_options("%command% --safe", "/tmp/trainer.exe")


def test_unbind_preserves_quoted_precommand_and_flag_values():
    current = (
        'bash -c "echo ready" PROTON_REMOTE_DEBUG_CMD="\'/home/deck/trainers/game.exe\'" '
        'PRESSURE_VESSEL_FILESYSTEMS_RW="/home/deck/trainers" %command% --label "two words"'
    )

    assert unbind_trainer_launch_options(current, "/home/deck/trainers/game.exe") == 'bash -c "echo ready" %command% --label "two words"'


def test_unbind_removes_trainer_keys_only_when_they_are_environment_assignments():
    current = (
        'PROTON_REMOTE_DEBUG_CMD PROTON_REMOTE_DEBUG_CMD="\'/home/deck/trainers/game.exe\'" '
        'PRESSURE_VESSEL_FILESYSTEMS_RW="/home/deck/trainers" %command% PRESSURE_VESSEL_FILESYSTEMS_RW'
    )

    assert unbind_trainer_launch_options(current, "/home/deck/trainers/game.exe") == (
        "PROTON_REMOTE_DEBUG_CMD %command% PRESSURE_VESSEL_FILESYSTEMS_RW"
    )


def test_unbind_preserves_single_quote_shell_semantics_for_every_unrelated_token():
    current = (
        "FOO='$HOME' bash -c 'echo $HOME' "
        "PROTON_REMOTE_DEBUG_CMD=\"'/home/deck/trainers/game.exe'\" "
        'PRESSURE_VESSEL_FILESYSTEMS_RW="/home/deck/trainers" '
        "%command% --label '$HOME'"
    )

    assert unbind_trainer_launch_options(current, "/home/deck/trainers/game.exe") == (
        "FOO='$HOME' bash -c 'echo $HOME' %command% --label '$HOME'"
    )


def test_bind_preserves_unquoted_home_precommand_and_round_trips_dark_souls_iii_options():
    current = "DXVK_ASYNC=1 ~/lsfg %command%"
    trainer_path = "/home/deck/trainers/Dark Souls III Trainer/trainer.exe"

    bound = bind_trainer_launch_options(current, trainer_path)

    assert '"~/lsfg"' not in bound
    assert bound.endswith("DXVK_ASYNC=1 ~/lsfg %command%")
    assert unbind_trainer_launch_options(bound, trainer_path) == current


def test_bind_rejects_unowned_manual_or_cheatdeck_values():
    current = 'PROTON_REMOTE_DEBUG_CMD="\'/manual/trainer.exe\'" PRESSURE_VESSEL_FILESYSTEMS_RW="/manual" %command%'

    with pytest.raises(LaunchOptionsConflictError, match="already managed"):
        bind_trainer_launch_options(current, "/game-cheats-deck/new.exe")


def test_unbind_rejects_mismatched_registry_ownership():
    current = 'PROTON_REMOTE_DEBUG_CMD="\'/manual/trainer.exe\'" PRESSURE_VESSEL_FILESYSTEMS_RW="/manual" %command%'

    with pytest.raises(LaunchOptionsConflictError, match="does not match"):
        unbind_trainer_launch_options(current, "/game-cheats-deck/recorded.exe")
