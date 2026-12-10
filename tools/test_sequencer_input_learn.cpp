#include <M5Unified.h>
#include "menu_data.hpp"
#define private public
#include "task_operator.hpp"
#undef private
#include "task_commander.cpp"
#include <cassert>
#include <cstdio>

using namespace kanplay_ns;

static menu_item_ptr find_source(uint16_t parent, const char* title, bool song, bool in_song = false)
{
  std::vector<uint16_t> children;
  menu_control.getChildrenMenuIDList(&children, parent);
  for (auto id : children) {
    auto item = menu_control.getItemByMenuID(id);
    const bool layer = in_song || strcmp(item->getTitleText(), "Mapping 2(Song)") == 0;
    if (item->getType() == menu_item_type_t::capture_control) {
      if (song == layer && strcmp(title, item->getTitleText()) == 0) { return item; }
    } else if (item->getType() == menu_item_type_t::mt_tree) {
      if (auto result = find_source(id, title, song, layer)) { return result; }
    }
  }
  return nullptr;
}

int main()
{
  system_registry = new system_registry_t;
  system_registry->init();
  system_registry->user_setting.setLanguage(def::lang::language_t::en);
  system_registry->user_setting.setGuideSound(false);
  system_registry->user_setting.setChatteringThreshold(0);
  task_operator_t op;
  registry_t::history_code_t cursor = 0;
  auto drain = [&]() {
    def::command::command_param_t command;
    bool pressed;
    while (system_registry->operator_command.getQueue(&cursor, &command, &pressed)) {
      op.commandProccessor(command, pressed);
    }
  };
  drain();
  for (bool song : {false, true}) {
    menu_control.openMenu(def::menu_category_t::menu_system);
    for (bool midi : {false, true}) {
      auto source = find_source(0, midi ? "MIDI Note" : "Ext Input", song);
      assert(source);
      auto& mapping = midi ? system_registry->control_mapping[song].midinote
                           : system_registry->control_mapping[song].external;
      // Receive each source through the actual external commander / operator queue.
      for (unsigned input = 0; input < (midi ? 128u : 32u); ++input) {
        commander_t external(1, false, 0), physical(1, true, 0);
        external.start(); physical.start();
        source->enter();
        assert(menu_control.isControlCaptureActive());
        if (midi) {
          system_registry->operator_command.addQueue({def::command::control_mapping_midi_input, int(input)});
        } else {
          external.update(uint32_t(1) << input, M5.millis(), &system_registry->command_mapping_external);
        }
        drain();
        assert(strcmp(source->getSelectorText(0), "Operate the unit") == 0);
        const uint8_t control = input % 32 + 1;
        const uint32_t bit = uint32_t(1) << (control - 1);
        system_registry->internal_input.setButtonBitmask(bit);
        physical.update(bit, M5.millis(), &system_registry->command_mapping_current);
        drain();
        const auto assigned = mapping.getCommandParamArray(input);
        assert(assigned.array[0] == def::command::command_param_t(def::command::internal_button, control));
        assert(strcmp(source->getSelectorText(0), "Assigned") == 0);
        assert(!system_registry->chord_play.getChordMinorSwap());
        menu_control.captureInternalControl(control == 32 ? 1 : control + 1);
        assert(mapping.getCommandParamArray(input) == assigned);
        source->exit();
        system_registry->internal_input.setButtonBitmask(0);
        physical.update(0, M5.millis(), &system_registry->command_mapping_current);
        external.update(0, M5.millis(), &system_registry->command_mapping_external);
        drain(); // Releases retain their consumed Learn command after closing.
        assert(!menu_control.isControlCaptureActive());
      }
      const auto previous = mapping.getCommandParamArray(0);
      source->enter();
      menu_control.captureInternalControl(4); // A target cannot be assigned before receiving a source.
      assert(mapping.getCommandParamArray(0) == previous);
      menu_control.captureInput(midi ? input_learn_source_t::external : input_learn_source_t::midi_note, 0);
      assert(strcmp(source->getSelectorText(1), "Waiting for input") == 0);
      M5.delay(5010);
      menu_control.serviceControlCapture();
      assert(strcmp(source->getSelectorText(0), "TIME OUT") == 0);
      menu_control.captureInput(midi ? input_learn_source_t::midi_note : input_learn_source_t::external, 0);
      menu_control.captureInternalControl(4);
      assert(mapping.getCommandParamArray(0) == previous);
      source->exit();
      source->enter();
      menu_control.captureInternalControl(20);
      assert(!menu_control.isControlCaptureActive());
      std::printf("PASS %s %s: every source, 32 targets, release isolation, timeout and cancel\n",
                  song ? "Song" : "Device", midi ? "MIDI" : "Ext");
    }
    for (bool section : {false, true}) {
      auto source = find_source(0, section ? "Section Button" : "Play Button", song);
      assert(source);
      for (unsigned index = 0; index < (section ? 4u : 15u); ++index) {
        commander_t physical(1, true, 0); physical.start();
        source->enter();
        const uint32_t bit = uint32_t(1) << (index + (section ? 15 : 0));
        physical.update(bit, M5.millis(), &system_registry->command_mapping_current);
        drain();
        assert(!menu_control.isControlCaptureActive());
        assert(system_registry->menu_status.getCurrentLevel() == 5);
        auto action = menu_control.getItemByMenuID(system_registry->menu_status.getCurrentMenuID());
        char title[24]; snprintf(title, sizeof(title), section ? "Section Btn %u" : "Button %u", index + 1);
        assert(strcmp(title, action->getTitleText()) == 0);
        const int value = action->getSelectingValue();
        physical.update(0, M5.millis(), &system_registry->command_mapping_current);
        drain();
        assert(action->getSelectingValue() == value);
        assert(action->execute());
        action->exit();
        assert(system_registry->menu_status.getCurrentLevel() == 3);
      }
      std::printf("PASS %s %s: physical selection, existing action editor and return path\n",
                  song ? "Song" : "Device", section ? "Section" : "Play");
    }
  }
  menu_control.openMenu(def::menu_category_t::menu_system);
  auto source = find_source(0, "MIDI Note", false);
  const auto previous = system_registry->control_mapping[0].midinote.getCommandParamArray(57);
  source->enter();
  menu_control.captureInput(input_learn_source_t::midi_note, 57);
  M5.delay(5010);
  menu_control.captureInternalControl(4); // Expire at input time, before the periodic service.
  menu_control.serviceControlCapture();
  assert(strcmp(source->getSelectorText(0), "TIME OUT") == 0);
  assert(system_registry->control_mapping[0].midinote.getCommandParamArray(57) == previous);
  source->exit();
  source->enter();
  system_registry->runtime_info.setGuiFlag_Menu(false);
  menu_control.serviceControlCapture();
  menu_control.captureInput(input_learn_source_t::midi_note, 57);
  menu_control.captureInternalControl(4);
  assert(!menu_control.isControlCaptureActive());
  assert(system_registry->control_mapping[0].midinote.getCommandParamArray(57) == previous);
  menu_control.openMenu(def::menu_category_t::menu_system);
  source->enter();
  menu_control.captureInput(input_learn_source_t::midi_note, 57);
  menu_control.captureInternalControl(4);
  system_registry->internal_input.setButtonBitmask(1);
  M5.delay(710);
  menu_control.serviceControlCapture();
  assert(menu_control.isControlCaptureActive());
  system_registry->internal_input.setButtonBitmask(0);
  menu_control.serviceControlCapture();
  assert(!menu_control.isControlCaptureActive());
  std::vector<uint8_t> json(def::app::max_file_len);
  auto& device = system_registry->control_mapping[0];
  const auto length = device.saveJSON(json.data(), json.size());
  assert(length > 0 && length < json.size());
  device.reset(); assert(device.loadJSON(json.data(), length));
  system_registry->control_mapping[1].reset();
  system_registry->updateControlMapping();
  system_registry->runtime_info.setGuiFlag_Menu(false);
  op.changeCommandMapping();
  auto swap = system_registry->command_mapping_midinote.getCommandParamArray(57);
  assert(swap.array[0] == def::command::command_param_t(def::command::internal_button, 4));
  for (auto command : swap.array) {
    if (command.command != def::command::none) { op.commandProccessor(command, true); }
  }
  assert(system_registry->chord_play.getChordMinorSwap());
  for (auto command : swap.array) {
    if (command.command != def::command::none) { op.commandProccessor(command, false); }
  }
  assert(!system_registry->chord_play.getChordMinorSwap());
  std::puts("PASS completion waits for release, .kmap round trip and learned Swap press/release");
}
