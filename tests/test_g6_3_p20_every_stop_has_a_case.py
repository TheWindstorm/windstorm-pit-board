"""P20 (#144, G6.3), the guard for a stop site that is new: every place the product stops, found by how its code
stops (a raise of one of its stop classes, sys.exit, an Out with a code that is not 0, and the exits of each main),
never by the words "Next step", has one line below. A site whose step is the person's names the P20 test that makes
it happen and reads its block; every other site says why it has no block. A site that is new, or a line whose site
is gone, is red here. This is a guard and never the proof: the proof is each named test, made to happen and read.

A site's key: the file, the function it is in (dotted when nested), how it stops, and its place among the sites of
that kind in that function, so a line moved within a file does not change it.
"""
import ast
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STOPS = {"Fail", "Doubled", "Unsuggested", "NoOption", "Stop", "Stopped", "Refused", "NotUndone", "Uncounted",
         "NoRecord", "Unread", "MapUnread", "NoLane", "LaneBusy"}
STOP_CALLS = {"floor_stop", "_say"}                 # a main's return of these is an exit with its own words

S = "test_g6_3_p20_one_block.py::test_G6_3_P20_"
U = "test_g6_3_p20_one_block_uninstall.py::test_G6_3_P20_"
FP = "test_g6_3_p20_one_block_folder_and_page.py::test_G6_3_P20_"
P144 = "test_g18_1_p144_a_settings_file_that_is_a_link.py::test_G18_1_P144_"
W191 = "test_g10_5_p191_the_status_line_on_windows.py::test_G10_5_P191_"
P260 = "test_g7_0_p260_no_hook_or_pitboard_line_lets_the_install_manager_install_python.py::test_G7_0_P260_"
P391 = "test_g18_1_p391_a_setup_that_stops_leaves_everything_as_it_was.py::test_G18_1_P391_"
P398 = "test_g18_1_p398_ctrl_c_in_the_middle_of_setup.py::test_G18_1_P398_"
BEFORE = S + "a_setup_that_stops_before_any_write_ends_with_one_block_and_its_step_works"
AFTER = S + "a_setup_that_stops_after_a_write_ends_with_one_block"
ARGS = "none: a refusal of the command's own words or of the state an ask is in; the agent's to change"
READ = "none: a read or a count that could not be made, said; no step is named"
BUSY = "none: a lane or the page being written by another command; the same command again in a moment"
PASS = "none: passes on a code whose words were printed where it was made"

CASES = {
    # ---------------------------------------------------------------- alarm.py (P340: its own command line, said in one line)
    "alarm.py __enter__ raise Stop 1": BUSY,
    "alarm.py join raise Stop 1": "none: a fault of the tool that joins, never of the person's",
    "alarm.py later raise Stop 1": ARGS,
    "alarm.py later raise Stop 2": ARGS,
    "alarm.py choose raise Stop 1": ARGS,
    "alarm.py choose raise Stop 2": ARGS,
    "alarm.py choose raise Stop 3": ARGS,
    "alarm.py choose raise Stop 4": "none: the command or address was tried and failed; what it answered is said, and it is not kept",
    "alarm.py main raise Stop 1": "agent: the setup of a tool that brings the alarm, as it says",
    "alarm.py main return 1": "agent: on made no timer; its first line says why and what to do, as setup's own line does",
    "alarm.py main return 2": "none: off could not take away what it names",
    "alarm.py main return 3": "none: read by the tool that leaves (leave.py says what stays)",
    "alarm.py main return 4": ARGS,
    "alarm.py main return 5": PASS,
    "alarm.py main return 6": "none: a file of the alarm's own that could not be read or written, named by its fault",
    "alarm.py - sys.exit 1": PASS,
    # ---------------------------------------------------------------- cli.py
    "cli.py error raise Fail 1": ARGS,
    "cli.py parse_words raise Fail 1": "agent: the encoding line it prints, then the same command again (P295 (c))",
    "cli.py parse_words raise Fail 2": ARGS,
    "cli.py parse_words raise Fail 3": "agent: the words saved with no byte order mark, or one at the very start, then the "
                                       "same command again (P305)",
    "cli.py parse_words raise Fail 4": ARGS,
    "cli.py parse_words raise Fail 5": ARGS,
    "cli.py parse_words raise Fail 6": ARGS,
    "cli.py parse_words raise Fail 7": ARGS,
    "cli.py parse_words raise Fail 8": ARGS,
    "cli.py parse_words raise Fail 9": "agent: the step it prints for the cause it names (the encoding line, the file saved "
                                       "with a BOM, or both), then the same command again (P295 (c), P305)",
    "cli.py parse_words raise Fail 10": "agent: the check line first, exactly as printed, then the same command again "
                                        "(P305)",
    "cli.py parse_words raise Fail 11": ARGS,
    "cli.py take_words raise Fail 1": "agent: the same command, its words on standard input in the form it prints, "
                                      "checked first (P295 (c))",
    "cli.py take_words raise Fail 2": ARGS,
    "cli.py take_words raise Fail 3": READ,
    "cli.py take_words raise Fail 4": ARGS,
    "cli.py take_words raise Fail 5": ARGS,
    "cli.py _ask_id raise Fail 1": ARGS,
    "cli.py _deadline raise Fail 1": ARGS,
    "cli.py __init__ raise Fail 1": "none: the lane is not known; the lane's own map says which (P103 is the hook's)",
    "cli.py _known raise Fail 1": READ,
    "cli.py _known raise Fail 2": "agent: the lane's own key, or its first `pitboard add`; the person's `pitboard lanes` "
                                  "shows the keys (P337)",
    "cli.py _target raise Fail 1": ARGS,
    "cli.py _target raise Fail 2": ARGS,
    "cli.py _target raise Doubled 1": "agent: the same command again with the uid it names",
    "cli.py _target raise Fail 3": ARGS,
    "cli.py _write raise Fail 1": ARGS,
    "cli.py _can_answer raise Fail 1": "none: close call g (only the operator can replace an agent's answer), left as it is",
    "cli.py _add raise Fail 1": ARGS,
    "cli.py _add raise Fail 2": ARGS,
    "cli.py _choice raise Fail 1": ARGS,                                          # P91: --option with --suggested
    "cli.py cmd_update raise Fail 1": ARGS,
    "cli.py cmd_update raise Fail 2": ARGS,
    "cli.py cmd_update raise Fail 3": ARGS,
    "cli.py cmd_update raise Fail 4": ARGS,
    "cli.py cmd_update.build raise Fail 1": ARGS,
    "cli.py cmd_update.build raise Fail 2": ARGS,
    "cli.py _picked raise NoOption 1": ARGS,                                      # P91: a number the ask does not hold
    "cli.py cmd_answer raise Fail 1": ARGS,
    "cli.py answer_line raise NoOption 1": ARGS,
    "cli.py answer_line.build raise Unsuggested 1": ARGS,
    "cli.py _status_input raise Fail 1": "agent: the call it prints, which closes its input (P353)",
    "cli.py cmd_list raise Fail 1": ARGS,                                         # P354: --seen with --all-lanes
    "cli.py cmd_board raise Fail 1": ARGS,
    "cli.py _home_unread raise Fail 1": "none: on Windows, the words setup's plan says for a character this "
                                        "version cannot write in the status line setting, naming it (P283)",
    "cli.py _home_unread raise Fail 2": "test_g7_2_p330_a_home_closed_to_this_window_is_named_with_its_step.py::"
                                        "test_G7_2_P330_setup_names_a_closed_home_and_its_step",
    "cli.py _home_unread raise Fail 3": "test_g18_1_p283_a_home_that_could_not_be_read_is_never_not_pit_boards.py::"
                                        "test_G18_1_P283_a_home_closed_to_this_user_is_said_as_could_not_be_read_"
                                        "and_its_step_works",
    "cli.py cmd_setup raise Fail 1": ARGS,                                        # P349: --no-auto-update with --folder
    "cli.py cmd_setup raise Fail 2": S + "a_home_that_is_not_pit_boards_alone_ends_with_one_block",
    "cli.py cmd_setup raise Fail 3": S + "a_record_setup_cannot_read_ends_with_one_block",
    "cli.py cmd_setup raise Fail 4": ARGS,
    "cli.py cmd_setup raise Fail 5": ARGS,
    "cli.py cmd_setup raise Fail 6": BEFORE,
    "cli.py cmd_setup raise Fail 7": S + "a_read_for_the_plan_that_fails_ends_with_one_block",
    "cli.py cmd_setup raise Fail 8": "test_g18_1_p381_what_another_program_wrote_since_the_plan_is_kept.py::"
        "test_G18_1_P381_where_setup_cannot_decide_it_writes_nothing_there_and_names_the_step",
    "cli.py cmd_setup raise Fail 9": P391 + "the_accounts_setup_says_nothing_changed_only_where_it_is_so",
    "cli.py cmd_setup raise Fail 10": AFTER,
    "cli.py cmd_setup raise Fail 11": S + "a_home_that_cannot_be_made_ends_with_one_block",
    "cli.py cmd_setup raise Fail 12": S + "a_setting_not_read_back_ends_with_one_block",
    "cli.py _own_eyes raise Fail 1": "none: the person's own no at their terminal; nothing changed",
    "cli.py _setup_folder raise Fail 1": FP + "setup_for_one_folder_in_the_home_folder_ends_with_one_block",
    "cli.py _setup_folder raise Fail 2": FP + "a_setup_for_one_folder_whose_undo_could_not_put_it_back_ends_with_one_block",
    "cli.py _commands_run raise Fail 1": S + "a_setup_whose_commands_will_not_run_ends_with_one_block",
    "cli.py cmd_show raise Fail 1": ARGS,
    "cli.py cmd_page Out(code) 1": FP + "a_page_that_cannot_be_written_over_what_is_not_pit_boards_ends_with_one_block",
    "cli.py cmd_page Out(code) 2": "agent: the same asks read in this terminal, pitboard list --all-lanes",
    "cli.py cmd_self_update raise Fail 1": ARGS,
    "cli.py cmd_self_update raise Fail 2": READ,
    "cli.py cmd_self_update raise Fail 3": ARGS,
    "cli.py cmd_self_update raise Fail 4": READ,
    "cli.py cmd_self_update raise Fail 5": ARGS,
    "cli.py cmd_self_update raise Fail 6": READ,
    "cli.py cmd_self_update raise Fail 7": ARGS,
    "cli.py _followed raise Fail 1": "test_g18_1_p389_a_link_the_system_does_not_follow_is_named_with_its_step.py::"
        "test_G18_1_P389_a_link_the_system_does_not_follow_is_named_with_one_step_and_nothing_is_written",
    "cli.py _part_home raise Fail 1": "test_g2_1_p397_a_home_by_a_relative_path_is_refused_with_one_step.py::"
        "test_G2_1_P397_what_writes_refuses_a_relative_home_before_any_write_and_names_the_step",
    "cli.py main return 1": "launcher: the launcher's floor (G21.15), printed before Pit Board runs; not in P20's row",
    "cli.py main return 2": PASS,
    # ---------------------------------------------------------------- folder.py
    "folder.py _asked raise Uncounted 1": READ,
    "folder.py _asked raise Uncounted 2": READ,
    "folder.py _ps_lines raise Uncounted 1": READ,
    "folder.py _ps_lines raise Uncounted 2": READ,
    "folder.py sessions_in raise Uncounted 1": READ,
    "folder.py _cwd_of raise Uncounted 1": READ,
    "folder.py _cwd_of raise Uncounted 2": READ,
    "folder.py _load raise Refused 1": "none: the folder's settings are not a JSON object; nothing changed, no step named",
    "folder.py installed_here raise Unread 1": READ,
    "folder.py installed_here raise Unread 2": READ,
    "folder.py installed_here raise Unread 3": READ,
    "folder.py check raise Refused 1": ARGS,
    "folder.py check raise Refused 2": READ,
    "folder.py check raise Refused 3": ARGS,
    "folder.py check raise Refused 4": READ,
    "folder.py check raise Refused 5": FP + "setup_for_one_folder_in_the_home_folder_ends_with_one_block",
    "folder.py check raise Refused 6": READ,
    "folder.py check raise Refused 7": FP + "setup_for_one_folder_with_two_sessions_in_it_ends_with_one_block",
    "folder.py check raise Refused 8": P391 + "what_the_plan_can_see_it_says_and_apply_then_changes_nothing",
    "folder.py check raise Refused 9": "agent: undo it first, the agent's own command; where the folder was "
                                           "moved, the person's one line (P413's test runs it)",
    "folder.py check raise Refused 10": READ,
    "folder.py check raise Refused 11": P144 + "a_folders_link_whose_file_setup_cannot_use_stops_with_nothing_changed",
    "folder.py check raise Refused 12": P391 + "what_the_plan_can_see_it_says_and_apply_then_changes_nothing",
    "folder.py check raise Refused 13": "none: the folder sets its own statusLine; nothing changed, no step named",
    "folder.py check raise Refused 14": "none: the plugin is already set there; nothing changed",
    "folder.py check raise Refused 15": "none: the folder's settings set another PITBOARD_HOME; nothing changed",
    "folder.py check raise Refused 16": READ,
    "folder.py check raise Refused 17": READ,
    "folder.py check raise Refused 18": "none: Claude Code's config folder here is not the one Pit Board reads (P56); "
                                        "nothing changed, no step named",
    "folder.py _home_items raise Refused 1": P391 + "what_the_plan_can_see_it_says_and_apply_then_changes_nothing",
    "folder.py precheck raise Refused 1": READ,
    "folder.py apply raise NotUndone 1": FP + "a_setup_for_one_folder_whose_undo_could_not_put_it_back_ends_with_one_block",
    "folder.py undo raise Refused 1": READ,
    # ---------------------------------------------------------------- hooks.py, lane.py, page.py, store.py
    "hooks.py user_prompt_submit raise LaneBusy 1": BUSY,
    "hooks.py user_prompt_submit raise LaneBusy 2": BUSY,
    "hooks.py user_prompt_submit raise LaneBusy 3": BUSY,                         # P91: an option by its number
    "lane.py read_map raise MapUnread 1": "none: out of P20's scope, the hook's text (P103, close call b)",
    "lane.py read_map raise MapUnread 2": "none: out of P20's scope, the hook's text (P103, close call b)",
    "lane.py find raise NoLane 1": READ,
    "lane.py find raise NoLane 2": ARGS,
    "lane.py _a_key raise NoLane 1": ARGS,
    "page.py __enter__ raise LaneBusy 1": BUSY,
    "hooks.py _from_outside raise Unread 1": READ,
    "hooks.py _from_outside raise Unread 2": READ,
    "store.py told_to raise Unread 1": READ,
    "store.py told_to raise Unread 2": READ,
    "store.py at_a_line_end raise Unread 1": READ,
    "store.py __enter__ raise LaneBusy 1": BUSY,
    "store.py read_from raise Unread 1": READ,
    "store.py log_size raise Unread 1": READ,
    "store.py log_there raise Unread 1": READ,
    "store.py lane_keys raise Unread 1": READ,
    "store.py notes raise Unread 1": READ,
    # ---------------------------------------------------------------- from_powershell.py (P303, before launch.py runs)
    "from_powershell.py main return 1": "none: the words did not arrive; the same command again",
    "from_powershell.py main return 2": "agent: a new session, then the same command, then Pit Board installed again",
    "from_powershell.py - sys.exit 1": PASS,
    # ---------------------------------------------------------------- launch.py (layer 4, a question to the coordinator)
    "launch.py main return 1": "launcher: the launcher's floor (G21.15), on a Python older than leave.py's helper; not in P20's row",
    "launch.py main return 2": PASS,
    "launch.py main return 3": PASS,
    # leave.py nowhere: launch.py's words when no version runs, loaded only then (P232); its returns moved from main
    "leave.py nowhere return 1": "agent: P145's line where the choice of a version raised: claude plugin list",
    "leave.py nowhere return 2": "agent: P253's step for code that raises at its import: the folder put back, the file "
                                "the system refused put right, or Pit Board installed again",
    "leave.py nowhere return 3": READ,
    "leave.py nowhere return 4": "agent: P64's line to put the plugin back, a claude command",
    "leave.py nowhere return 5": "agent: P232's step, the not-whole folder taken away then a claude command, or the version taken off update/bad-versions",
    "leave.py nowhere return 6": "launcher: P63's 'then, in a new Claude Code session', printed before Pit Board runs; not in P20's row",
    "leave.py nowhere return 7": ("test_g18_3_p325_a_home_that_could_not_be_read_is_never_said_off.py::"   # P325
                                  "test_G18_3_P325_the_step_line_is_said_whole"),
    "leave.py nowhere return 8": "none: no installed version found; said",
    "launch.py _nowhere return 1": ("test_g18_3_p247_one_line_finishes_where_claude_code_orphans_its_folder.py::"
                                    "test_G18_3_P247_no_copy_can_run_and_the_folder_is_pit_boards_alone_the_persons_line_deletes_it"),
    "launch.py _nowhere return 2": "none: no copy in the home at all and no version: no installed version found; said",
    "launch.py _nowhere return 3": "none: P396's line for a hook, without leave.py: the plugin uninstalled and installed again",
    "launch.py _nowhere return 4": "agent: P232's fixed line, leave.py not read: claude plugin list (and for the home's copy a new session, whose hooks write it again)",
    "launch.py - sys.exit 1": PASS,
    # ---------------------------------------------------------------- leave.py (uninstall)
    "leave.py read_bytes raise Unread 1": READ + " (uninstall's census keeps it; its step is in the block below)",
    "leave.py _object_of raise Unread 1": READ + " (as above)",
    "leave.py _object_of raise Unread 2": READ + " (as above)",
    "leave.py _leads_nowhere raise Unread 1": READ + " (P58: a place that cannot be looked at; the census keeps it, and its step is in the line)",
    "leave.py _leads_nowhere raise Unread 2": READ + " (P58: a place that cannot be looked at; the census keeps it, and its step is in the line)",
    "leave.py _leads_nowhere raise Unread 3": READ + " (P58: a place that cannot be looked at; the census keeps it, and its step is in the line)",
    "leave.py _runs raise Unread 1": READ + " (P58: a place that cannot be looked at; the census keeps it, and its step is in the line)",
    "leave.py _runs raise Unread 2": READ + " (P58: a place that cannot be looked at; the census keeps it, and its step is in the line)",
    "leave.py _bare raise Unread 1": READ + " (P58: a place that cannot be looked at; the census keeps it, and its step is in the line)",
    "leave.py _bare raise Unread 2": READ + " (P243: a bare claude on Windows; the census keeps it, and its step is in the line)",
    "leave.py _entries raise Unread 1": READ + " (P58: a place that cannot be looked at; the census keeps it, and its step is in the line)",
    "leave.py _path_folders raise Unread 1": READ + " (P58: a place that cannot be looked at; the census keeps it, and its step is in the line)",
    "leave.py _installs raise Unread 1": READ + " (as above)",
    "leave.py _staying raise Unread 1": "test_g18_3_p236_the_plugin_cache_on_every_road.py::"
                                        "test_G18_3_P236_a_plugin_list_that_cannot_be_read_is_said_for_an_unmarked_folder",
    "leave.py listed_after raise Unread 1": READ + " (as above)",
    "leave.py folder_undo raise NoRecord 1": READ + " (as above)",
    "leave.py _original_from_wrapper raise Unread 1": READ + " (as above)",
    "leave.py _original_from_wrapper raise Unread 2": READ + " (as above)",
    "leave.py wrapper_read raise Unread 1": READ + " (as above)",
    "leave.py count_asks raise Unread 1": READ + " (as above)",
    "leave.py lock_holder raise Unread 1": READ + " (as above)",
    "leave.py lock_holder raise Unread 2": READ + " (as above)",
    "leave.py lock_holder raise Unread 3": READ + " (as above)",
    "leave.py lock_holder raise Unread 4": READ + " (P336: Windows' try of a lock byte said something other than held)",
    "leave.py _files_in.unread raise Unread 1": READ + " (as above)",
    "leave.py registry raise Unread 1": READ + " (as above)",
    "leave.py neighbours raise Unread 1": READ + " (P349: the switch stays on, and its line says how to turn it off)",
    "leave.py neighbours raise Unread 2": READ + " (P349: the switch stays on, and its line says how to turn it off)",
    "leave.py copied_word raise Unread 1": "test_g18_1_p349_setup_switches_on_the_catalogs_automatic_update.py::"
                                           "test_G18_1_P349_where_the_copy_could_not_be_read_no_word_is_left_and_that_is_said_with_the_step",
    "leave.py main return 1": ARGS,
    "leave.py main return 2": ("test_g18_3_p247_one_line_finishes_where_claude_code_orphans_its_folder.py::"
                               "test_G18_3_P247_a_claude_named_by_no_full_path_changes_nothing"),
    "leave.py main return 3": "test_g18_1_p389_a_link_the_system_does_not_follow_is_named_with_its_step.py::"
        "test_G18_1_P389_a_link_the_system_does_not_follow_is_named_with_one_step_and_nothing_is_written",
    # leave.py _main: main's body, moved so that the claude named by --claude is held only for this call (P247)
    "leave.py _main return 1": ("test_g18_3_p388_the_delete_flag_with_one_folder_says_why_not.py::"
                                "test_G18_3_P388_the_delete_flag_with_one_folder_says_why_not_and_names_that_folders_own_step"),
    "leave.py _main return 2": "agent: close call f (--delete-asks-and-log away from the person's own terminal), left as it is",
    "leave.py _main return 3": U + "an_uninstall_stopped_at_a_record_it_cannot_read_ends_with_one_block",
    "leave.py _main return 4": READ,
    "leave.py _main return 5": "none: the person's own no at their terminal; nothing changed",
    "leave.py _main return 6": ("test_g18_3_p399_no_count_is_asked_where_nothing_will_be_deleted.py::"
                                "test_G18_3_P399_a_cause_put_right_while_the_run_waited_stops_it_before_any_change"),
    "leave.py _main return 7": U + "an_uninstall_stopped_by_a_removal_refused_ends_with_one_block_and_its_line_finishes",
    "leave.py - sys.exit 1": PASS,
    # ---------------------------------------------------------------- setup.py
    "setup.py folder_there raise Stop 1": P391 + "what_the_plan_can_see_it_says_and_apply_then_changes_nothing",
    "setup.py ask_first raise Stop 1": BEFORE,
    "setup.py _file_item raise Stop 1": S + "a_file_of_pit_boards_own_it_cannot_read_ends_with_one_block",
    "setup.py ask_folder raise Stop 1": P144 + "a_folders_record_that_cannot_be_read_stops_the_accounts_setup_and_is_"
                                        "never_no_record",
    "setup.py ask_folder raise Stop 2": P144 + "the_accounts_setup_stops_at_a_link_into_a_folder_that_another_home_is_"
                                        "set_up_for",
    "setup.py python_word raise Stop 1": W191 + "P20_a_python_that_could_not_be_told_ends_with_one_block_and_its_step_works",
    "setup.py python_word raise Stop 2": W191 + "P20_a_python_setup_cannot_name_ends_with_one_block_and_its_step_works",
    "setup.py own_python_word raise Stop 1": P260 + "an_alias_setup_runs_under_ends_with_one_block_and_its_step_works",
    "setup.py own_python_word raise Stop 2": P260 + "a_path_of_its_own_python_no_shell_names_ends_with_one_block_and_its_step_"
                                             "works",
    "setup.py plan_minimal raise Stop 1": S + "a_copy_of_pit_board_that_is_not_whole_ends_with_one_block",
    "setup.py plan_minimal raise Stop 2": "test_g21_4_p56_account_setup_under_another_config_folder.py::test_G21_4_P56_"
                                          "setup_for_the_account_under_another_config_folder_stops_before_anything_is_"
                                          "written",
    "setup.py plan_minimal raise Stop 3": P144 + "a_link_whose_file_setup_cannot_use_stops_setup_with_nothing_changed",
    "setup.py plan_minimal raise Stop 4": P391 + "what_the_plan_can_see_it_says_and_apply_then_changes_nothing",
    "setup.py plan_minimal raise Stop 5": BEFORE,
    "setup.py plan_minimal raise Stop 6": BEFORE,
    "setup.py plan_minimal raise Stop 7": BEFORE,
    "setup.py plan_minimal raise Stop 8": S + "a_status_line_that_is_not_an_object_ends_with_one_block",
    "setup.py plan_minimal.unsure raise Stop 1": (
        "test_g10_5_p371_setup_never_takes_its_own_line_for_the_persons.py::"
        "test_G10_5_P371_P20_a_statusline_cmd_in_a_folder_that_is_gone_ends_with_one_block"),
    "setup.py apply raise Stopped 1": AFTER,
    "setup.py apply raise Stopped 2": P398 + "a_ctrl_c_in_the_accounts_setup_says_what_is_left_and_the_next_run_goes_"
                                      "through",
    "setup.py _switch_on raise Unread 1": READ + " (P349: the file changed since the plan; setup stops there, in apply's own block)",
    "setup.py _switch_on raise Unread 2": READ + " (P349: the file changed since the plan; setup stops there, in apply's own block)",
    "setup.py _switch_on raise Unread 3": READ + " (P381: the file is empty now; setup stops there, in apply's own block)",
    # ---------------------------------------------------------------- updates.py (P348: the state is "could not be read"; P349: setup leaves the switch)
    "updates.py _object raise Unread 1": READ,
    "updates.py _part raise Unread 1": READ,
    "updates.py _company raise Unread 1": READ,
    "updates.py _company raise Unread 2": READ,
    "updates.py _company raise Unread 3": READ,
    "updates.py _set raise Unread 1": READ,
    "updates.py source_of raise Unread 1": READ,
    "updates.py state raise Unread 1": READ,
    "updates.py _answer raise Unread 1": READ,
    "updates.py _answer raise Unread 2": READ,
    "updates.py _answer raise Unread 3": READ,
}


# The functions whose return is the program's exit code: each file's main (leave.py's body is its _main), and the launcher's answer when no version
# runs (launch.py's _nowhere, and leave.py's nowhere that it loads, P232).
MAINS = ("main", "_main", "_nowhere", "nowhere")                 # _main: leave.py main's body (P247)


def sites(root):
    """Every stop site under root/pitboard, as its key."""
    keys = []
    for fn in sorted(os.listdir(os.path.join(root, "pitboard"))):
        if not fn.endswith(".py"):
            continue
        with open(os.path.join(root, "pitboard", fn), encoding="utf-8") as f:
            tree = ast.parse(f.read())
        found, stack = [], []

        class Find(ast.NodeVisitor):
            def visit_FunctionDef(self, n):
                stack.append(n.name)
                self.generic_visit(n)
                stack.pop()
            visit_AsyncFunctionDef = visit_FunctionDef

            def visit_Raise(self, n):
                c = n.exc.func if isinstance(n.exc, ast.Call) else None
                name = c.attr if isinstance(c, ast.Attribute) else getattr(c, "id", None)
                if name in STOPS:
                    found.append((n.lineno, "raise " + name))
                self.generic_visit(n)

            def visit_Return(self, n):
                v = n.value
                called = getattr(v.func, "id", getattr(v.func, "attr", "")) if isinstance(v, ast.Call) else None
                if stack and stack[-1] in MAINS and v is not None and not (
                        isinstance(v, ast.Constant) and v.value in (0, None)) and called in (None,) + tuple(STOP_CALLS):
                    found.append((n.lineno, "return"))
                self.generic_visit(n)

            def visit_Call(self, n):
                if isinstance(n.func, ast.Attribute) and n.func.attr == "exit" and getattr(n.func.value, "id", "") == "sys":
                    found.append((n.lineno, "sys.exit"))
                elif getattr(n.func, "id", None) == "Out" and any(
                        k.arg == "code" and not (isinstance(k.value, ast.Constant) and k.value.value == 0)
                        for k in n.keywords):
                    found.append((n.lineno, "Out(code)"))
                self.generic_visit(n)

            def generic_visit(self, n):
                for child in ast.iter_child_nodes(n):
                    child._in = ".".join(stack) or "-"
                super().generic_visit(n)

        Find().visit(tree)
        func_of = {}
        for n in ast.walk(tree):
            if hasattr(n, "lineno") and hasattr(n, "_in"):
                func_of.setdefault(n.lineno, n._in)
        seen = {}
        for line, kind in sorted(found):
            k = (fn, func_of.get(line, "-"), kind)
            seen[k] = seen.get(k, 0) + 1
            keys.append(f"{fn} {k[1]} {kind} {seen[k]}")
    return keys


def test_G6_3_P20_every_stop_site_has_its_case_or_says_why_it_has_no_block():
    found = sites(ROOT)
    faults = [f"a stop site with no line here: {k}" for k in found if k not in CASES]
    faults += [f"a line here whose stop site is gone: {k}" for k in CASES if k not in found]
    for k, case in CASES.items():
        if "::" in case:                                  # a block: the test that makes it happen is there
            path, name = case.split("::")
            with open(os.path.join(ROOT, "tests", path), encoding="utf-8") as f:
                if f"def {name}(" not in f.read():
                    faults.append(f"{k}: its test is not there: {case}")
        elif case.split(":")[0] not in ("agent", "none", "asked", "launcher"):
            faults.append(f"{k}: neither a test nor a reason: {case!r}")
    assert not faults, "\n".join(faults)
