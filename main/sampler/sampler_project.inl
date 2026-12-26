// SPDX-License-Identifier: MIT
// Included by sampler_app.cpp. Project references are local IDs, never SD paths.


static uint32_t project_asset_id(const char* file)
{
  if (!file || strncmp(file, "ktproj:", 7)) return 0;
  if (file[7] < '1' || file[7] > '9' || strlen(file)>9) return 0;
  char* end = nullptr;
  const unsigned long id = strtoul(file + 7, &end, 10);
  return end && !*end && id <= 32 ? id : 0;
}

struct project_writer_t {
  uint32_t checksum = 0;
  std::vector<ktkit_asset_source_t> assets;

  std::string add(const int16_t* pcm, uint32_t frames, uint32_t rate)
  {
    const auto* bytes = reinterpret_cast<const uint8_t*>(pcm);
    for (const auto& asset : assets) {
      if (asset.data == bytes && asset.frames == frames && asset.sample_rate == rate)
        return "ktproj:" + std::to_string(asset.id);
    }
    const uint32_t id = assets.size() + 1;
    assets.push_back({id, bytes, frames * 2u, rate, frames});
    return "ktproj:" + std::to_string(id);
  }

  bool write(const char* path, JsonDocument& doc)
  {
    const size_t length = measureJson(doc);
    if (length > ktproj_manifest_max) return false;
    uint8_t* bytes = temp_alloc(length + 1);
    if (!bytes) return false;
    const bool ok = serializeJson(doc, bytes, length + 1) == length
      && ktkit_write_atomic(path, ktkit_kind_t::project, bytes, length, assets, tick_kit_save, &checksum);
    free(bytes);
    return ok;
  }
};

template<typename Layer>
static void write_project_layer(JsonObject part, const Layer& slot)
{
  part["start"] = slot.start_frame;
  part["end"] = slot.end_frame;
  part["sampleVolume"] = slot.volume_q8;
  part["samplePitch"] = slot.pitch_q8;
  part["baseNote"] = slot.base_note;
  part["synthLoopStart"] = slot.synth_loop_start;
  part["synthLoopEnd"] = slot.synth_loop_end;
  part["synthLoopCrossfade"] = slot.synth_loop_crossfade;
  part["synthSustainMode"] = (uint8_t)slot.synth_sustain_mode;
  part["synthAttackMs"] = slot.synth_attack_ms;
  part["synthReleaseMs"] = slot.synth_release_ms;
  part["synthDelay100us"] = slot.synth_delay_100us;
  part["synthHoldMs"] = slot.synth_hold_ms;
  part["synthDecayMs"] = slot.synth_decay_ms;
  part["synthSustainLevelQ15"] = slot.synth_sustain_level_q15;
  part["synthTuneCents"] = slot.synth_tune_cents;
}

static void restore_project_loop(JsonObjectConst item, sample_slot_t& slot)
{
  const uint32_t start = item["synthLoopStart"] | 0u;
  const uint32_t end = item["synthLoopEnd"] | 0u;
  if (start < slot.frames && end <= slot.frames && end > start + 31) {
    slot.synth_loop_start = start;
    slot.synth_loop_end = end;
    slot.synth_loop_crossfade = std::min<uint32_t>(item["synthLoopCrossfade"] | 0u,
      std::min<uint32_t>(65535, (end-start)/4));
    slot.synth_sustain_auto = item["sustainAuto"] | false;
    slot.synth_sustain_confidence = item["sustainConfidence"] | 0;
  }
}

// Reserve the currently playing project until all CRCs and references pass.
// If two projects cannot coexist, only reread the assets that did not fit.
struct project_reader_t {
  ktkit_package_t package;
  std::string path;
  int16_t* pcm[32] = {};
  sample_asset_t* shared[32] = {};
  ~project_reader_t() { for (auto* p : pcm) free(p); }

  static uint8_t* stage(void* context, const ktkit_asset_info_t& asset)
  {
    if (!asset.id || asset.id > 32) return nullptr;
#if !defined(M5UNIFIED_PC_BUILD)
    if (heap_caps_get_free_size(MALLOC_CAP_SPIRAM) < asset.size + 512 * 1024) return nullptr;
#endif
    auto& ptr = static_cast<project_reader_t*>(context)->pcm[asset.id-1];
    ptr = audio_pcm_alloc(asset.size);
    return reinterpret_cast<uint8_t*>(ptr);
  }

  bool open(const char* source)
  {
    path = source;
    return ktkit_open_validate(source, ktkit_kind_t::project,
      sampler_pool_t::pool_budget_bytes + beat_pool_t::pool_budget_bytes,
      package, tick_kit_save, stage, this);
  }

  const ktkit_asset_info_t* find(const char* token) const
  {
    return ktkit_find_asset(package, project_asset_id(token));
  }

  bool check(JsonDocument& doc, bool resume)
  {
    if (strcmp(doc["kind"] | "", "project") || (doc["version"] | 0) != project_format_version
     || !doc["samples"].is<JsonArray>() || !doc["beat"]["pads"].is<JsonArray>()
     || !doc["loop"]["sections"].is<JsonArray>() || !doc["loop"]["sections"].size()
     || doc["loop"]["sections"].size() > loop_section_max
     || (!resume && (!doc["music"].isNull() || (doc["resume"] | false)))) return false;
    for (JsonObject section : doc["loop"]["sections"].as<JsonArray>()) {
      if (!section["events"].is<JsonArray>() || section["events"].size() > loop_event_max) return false;
    }
    uint32_t used = 0, single = 0, samples = 0, drums = 0;
    auto check_ref = [&](JsonObject item, bool beat, bool exclusive, bool slice) {
      const char* file = item["file"] | "";
      if (resume && strncmp(file, "ktproj:", 7)) return true;
      const auto* asset = find(file);
      if (!asset || asset->sample_rate > 48000 || asset->frames < 16
       || asset->frames > asset->sample_rate * (beat ? beat_pool_t::max_sample_sec : sampler_pool_t::max_sample_sec)) return false;
      const uint32_t bit = 1u << (asset->id - 1);
      if ((single & bit) || (exclusive && (used & bit))) return false;
      if (!(used & bit)) (beat ? drums : samples) += asset->size;
      used |= bit;
      if (exclusive) single |= bit;
      const uint32_t offset = slice ? item["assetOffsetFrames"] | 0u : 0;
      const uint32_t count = slice ? item["sliceFrames"] | asset->frames : asset->frames;
      return offset < asset->frames && count >= 16 && count <= asset->frames - offset;
    };
    for (bool beat : {false,true}) {
      bool seen[def::pad::pad_count] = {};
      JsonArray pads = beat ? doc["beat"]["pads"].as<JsonArray>() : doc["samples"].as<JsonArray>();
      for (JsonObject item : pads) {
        const int pad = item["internalPad"] | -1;
        if (pad < 0 || pad >= def::pad::pad_count || seen[pad] || !check_ref(item,beat,beat,!beat)) return false;
        seen[pad] = true;
      }
    }
    const char* format = doc["beat"]["format"] | "";
    if (strcmp(format,"audio") && strcmp(format,"pattern") && strcmp(format,"none")) return false;
    if (!strcmp(format,"audio") && !check_ref(doc["loop"]["background"].as<JsonObject>(),false,true,false)) return false;
    if (strcmp(format,"pattern") && doc["beat"]["pads"].size()) return false;
    for (const char* key : {"melody","chord","bass"}) {
      JsonObject part = doc["synth"][key].as<JsonObject>();
      const int source = part["source"] | -1;
      if (source < 0 || source > (int)synth_tone_source_t::kantan_synth) return false;
      if (source >= (int)synth_tone_source_t::file && !check_ref(part,false,false,false)) return false;
      if (!part["layer2"].isNull() && !check_ref(part["layer2"].as<JsonObject>(),false,false,false)) return false;
    }
    return samples <= sampler_pool_t::pool_budget_bytes && drums <= beat_pool_t::pool_budget_bytes
      && (resume || samples + drums == package.total_asset_bytes);
  }

  int16_t* take(const ktkit_asset_info_t& a)
  {
    auto& data = pcm[a.id-1];
    if (!data) {
      data = audio_pcm_alloc(a.size);
      if (!data || !ktkit_read_asset(path.c_str(), a, reinterpret_cast<uint8_t*>(data), a.size)) return nullptr;
    }
    int16_t* result = data;
    data = nullptr;
    return result;
  }

  sample_asset_t* acquire(const ktkit_asset_info_t& a)
  {
    auto& owner = shared[a.id-1];
    if (!owner) {
      auto* data = take(a);
      if (data) owner = sampler_pool_t::adoptProjectPcm(data, a.frames);
      if (!owner) free(data);
    }
    return owner;
  }
};

static void restore_project_layer(synth_layer_slot_t& slot, JsonObjectConst part)
{
  slot.start_frame = std::min<uint32_t>(part["start"] | 0u, slot.frames-1);
  slot.end_frame = std::clamp<uint32_t>(part["end"] | slot.frames, slot.start_frame+1,slot.frames);
  slot.volume_q8 = part["sampleVolume"] | 256u;
  slot.pitch_q8 = part["samplePitch"] | 256u;
  slot.base_note = std::min<uint8_t>(part["baseNote"] | 60u,127);
  slot.synth_attack_ms = part["synthAttackMs"] | 0u;
  slot.synth_release_ms = part["synthReleaseMs"] | 120u;
  slot.synth_delay_100us = part["synthDelay100us"] | 0u;
  slot.synth_hold_ms = part["synthHoldMs"] | 0u;
  slot.synth_decay_ms = part["synthDecayMs"] | 0u;
  slot.synth_sustain_level_q15 = std::min<uint16_t>(part["synthSustainLevelQ15"] | 32768u,32768);
  slot.synth_tune_cents = std::clamp<int>(part["synthTuneCents"] | 0,-100,100);
  slot.synth_tune_scale_q12 = tuning_scale_q12_from_cents_x10(slot.synth_tune_cents*10);
  const uint32_t start = part["synthLoopStart"] | 0u;
  const uint32_t end = part["synthLoopEnd"] | 0u;
  if (start >= slot.start_frame && start < end && end <= slot.end_frame) {
    slot.synth_loop_start = start;
    slot.synth_loop_end = end;
    slot.synth_loop_crossfade = std::min<uint32_t>(part["synthLoopCrossfade"] | 0u,(end-start)/4);
    slot.synth_sustain_mode = (sample_sustain_mode_t)std::min<int>(part["synthSustainMode"] | 0u,
                                                                  (int)sample_sustain_mode_t::manual);
  }
}
