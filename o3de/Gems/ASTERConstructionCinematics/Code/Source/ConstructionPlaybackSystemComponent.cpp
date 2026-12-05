/*
 * ASTER Construction Cinematics - O3DE runtime bridge.
 * Copyright (c) ASTER contributors. SPDX-License-Identifier: Apache-2.0
 */
#include "ConstructionPlaybackSystemComponent.h"

#include <AzCore/Serialization/EditContext.h>
#include <AzCore/Serialization/SerializeContext.h>
#include <AzCore/Debug/Trace.h>
#include <AzCore/std/algorithm.h>

#include <algorithm>
#include <cctype>
#include <cmath>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <sstream>

namespace ASTER::Cinematic
{
    namespace
    {
        AZStd::string ReadString(const rapidjson::Value& object, const char* key)
        {
            if (object.IsObject() && object.HasMember(key) && object[key].IsString())
            {
                return AZStd::string(object[key].GetString(), object[key].GetStringLength());
            }
            return {};
        }

        float ReadFloat(const rapidjson::Value& object, const char* key, float fallback = 0.0f)
        {
            if (object.IsObject() && object.HasMember(key) && object[key].IsNumber())
            {
                const double value = object[key].GetDouble();
                if (std::isfinite(value))
                {
                    return static_cast<float>(value);
                }
            }
            return fallback;
        }

        AZ::u32 ReadUint(const rapidjson::Value& object, const char* key, AZ::u32 fallback = 0)
        {
            if (object.IsObject() && object.HasMember(key) && object[key].IsUint())
            {
                return object[key].GetUint();
            }
            return fallback;
        }

        AZStd::vector<AZStd::string> ReadStringArray(const rapidjson::Value& object, const char* key)
        {
            AZStd::vector<AZStd::string> result;
            if (!object.IsObject() || !object.HasMember(key) || !object[key].IsArray())
            {
                return result;
            }

            for (const rapidjson::Value& item : object[key].GetArray())
            {
                if (item.IsString())
                {
                    result.emplace_back(item.GetString(), item.GetStringLength());
                }
            }
            return result;
        }

        bool Contains(const AZStd::vector<AZStd::string>& values, const AZStd::string& value)
        {
            return AZStd::find(values.begin(), values.end(), value) != values.end();
        }

        bool IsActiveAt(float timeSeconds, float start, float end)
        {
            if (std::abs(end - start) <= 1.0e-6f)
            {
                return std::abs(timeSeconds - start) <= 1.0e-6f;
            }
            return timeSeconds >= start && timeSeconds < end;
        }
    } // namespace

    void ConstructionPlaybackSystemComponent::Reflect(AZ::ReflectContext* context)
    {
        if (AZ::SerializeContext* serialize = azrtti_cast<AZ::SerializeContext*>(context))
        {
            serialize->Class<ConstructionPlaybackSystemComponent, AZ::Component>()
                ->Version(1)
                ->Field("ManifestPath", &ConstructionPlaybackSystemComponent::m_manifestPath)
                ->Field("FramesPerSecond", &ConstructionPlaybackSystemComponent::m_framesPerSecond)
                ->Field("PlaybackSpeed", &ConstructionPlaybackSystemComponent::m_playbackSpeed);

            if (AZ::EditContext* edit = serialize->GetEditContext())
            {
                edit->Class<ConstructionPlaybackSystemComponent>(
                    "ASTER Construction Playback", "Manifest-driven 4D construction timeline and frame-capture bridge")
                    ->ClassElement(AZ::Edit::ClassElements::EditorData, "")
                    ->Attribute(AZ::Edit::Attributes::AutoExpand, true)
                    ->DataElement(AZ::Edit::UIHandlers::Default, &ConstructionPlaybackSystemComponent::m_manifestPath,
                        "Scene manifest", "Path to an ASTER aster.cinematic.scene.v1 JSON manifest")
                    ->DataElement(AZ::Edit::UIHandlers::SpinBox, &ConstructionPlaybackSystemComponent::m_framesPerSecond,
                        "Frames per second", "Frame rate used by deterministic frame-index scrubbing")
                    ->DataElement(AZ::Edit::UIHandlers::Slider, &ConstructionPlaybackSystemComponent::m_playbackSpeed,
                        "Playback speed", "Playback multiplier for interactive real-time viewing");
            }
        }
    }

    void ConstructionPlaybackSystemComponent::GetProvidedServices(AZ::ComponentDescriptor::DependencyArrayType& provided)
    {
        provided.push_back(AZ_CRC_CE("ASTERConstructionPlaybackService"));
    }

    void ConstructionPlaybackSystemComponent::GetIncompatibleServices(AZ::ComponentDescriptor::DependencyArrayType& incompatible)
    {
        incompatible.push_back(AZ_CRC_CE("ASTERConstructionPlaybackService"));
    }

    void ConstructionPlaybackSystemComponent::GetRequiredServices(AZ::ComponentDescriptor::DependencyArrayType& required)
    {
        AZ_UNUSED(required);
    }

    void ConstructionPlaybackSystemComponent::GetDependentServices(AZ::ComponentDescriptor::DependencyArrayType& dependent)
    {
        AZ_UNUSED(dependent);
    }

    void ConstructionPlaybackSystemComponent::Activate()
    {
        PlaybackRequestBus::Handler::BusConnect();
        AZ::TickBus::Handler::BusConnect();

        if (!m_manifestPath.empty())
        {
            LoadManifestFromDisk(m_manifestPath);
        }
    }

    void ConstructionPlaybackSystemComponent::Deactivate()
    {
        m_playing = false;
        AZ::TickBus::Handler::BusDisconnect();
        PlaybackRequestBus::Handler::BusDisconnect();
        if (m_captureInFlight)
        {
            AZ::Render::FrameCaptureNotificationBus::Handler::BusDisconnect();
            m_captureInFlight = false;
        }
    }

    bool ConstructionPlaybackSystemComponent::ReadTimeRange(const rapidjson::Value& value, TimeRange& output)
    {
        output = {};
        if (value.IsNull())
        {
            return true;
        }
        if (!value.IsArray() || value.Size() != 2 || !value[0].IsNumber() || !value[1].IsNumber())
        {
            return false;
        }

        const double start = value[0].GetDouble();
        const double end = value[1].GetDouble();
        if (!std::isfinite(start) || !std::isfinite(end) || start < 0.0 || end < start)
        {
            return false;
        }

        output.m_timed = true;
        output.m_start = static_cast<float>(start);
        output.m_end = static_cast<float>(end);
        return true;
    }

    void ConstructionPlaybackSystemComponent::ResetManifest()
    {
        m_eventClips.clear();
        m_elementRequests.clear();
        m_cameraShots.clear();
        m_actorRequests.clear();
        m_machineRequests.clear();
        m_sharedEquipmentRequests.clear();
        m_durationSeconds = 0.0f;
        m_timeSeconds = 0.0f;
        m_framesPerSecond = AZStd::max<AZ::u32>(1, m_framesPerSecond);
        m_renderGateReady = false;
        m_loaded = false;
    }

    bool ConstructionPlaybackSystemComponent::LoadManifest(const AZStd::string& manifestPath)
    {
        m_playing = false;
        m_manifestPath = manifestPath;
        return LoadManifestFromDisk(manifestPath);
    }

    bool ConstructionPlaybackSystemComponent::LoadManifestFromDisk(const AZStd::string& manifestPath)
    {
        ResetManifest();

        std::ifstream input(manifestPath.c_str(), std::ios::binary);
        if (!input)
        {
            AZ_Warning("ASTER.Cinematics", false, "Cannot open ASTER scene manifest: %s", manifestPath.c_str());
            return false;
        }

        std::ostringstream stream;
        stream << input.rdbuf();
        const AZStd::string jsonText = stream.str().c_str();

        rapidjson::Document document;
        document.Parse(jsonText.c_str());
        if (document.HasParseError() || !document.IsObject())
        {
            AZ_Warning("ASTER.Cinematics", false, "ASTER scene manifest is not valid JSON: %s", manifestPath.c_str());
            return false;
        }

        const AZStd::string schema = ReadString(document, "schema");
        if (schema != "aster.cinematic.scene.v1")
        {
            AZ_Warning("ASTER.Cinematics", false, "Unsupported ASTER scene manifest schema: %s", schema.c_str());
            return false;
        }

        if (document.HasMember("render_profile") && document["render_profile"].IsObject())
        {
            m_framesPerSecond = ReadUint(document["render_profile"], "frames_per_second", 24);
        }
        if (m_framesPerSecond == 0 || m_framesPerSecond > 120)
        {
            AZ_Warning("ASTER.Cinematics", false, "Invalid manifest frame rate; expected 1-120 fps.");
            return false;
        }

        if (document.HasMember("validation") && document["validation"].IsObject())
        {
            m_renderGateReady = ReadString(document["validation"], "status") == "ready_for_scene_assembly";
        }

        // Publish stable BIM-to-engine element bindings once per manifest load.
        // Per-tick snapshots carry only lightweight element progress and IDs.
        if (document.HasMember("elements") && document["elements"].IsArray())
        {
            for (const rapidjson::Value& raw : document["elements"].GetArray())
            {
                if (!raw.IsObject())
                {
                    continue;
                }
                ElementSceneRequest element;
                element.m_elementId = ReadString(raw, "element_id");
                element.m_storeyId = ReadString(raw, "storey_id");
                element.m_kind = ReadString(raw, "kind");
                element.m_geometryUri = ReadString(raw, "geometry_uri");
                element.m_geometryStatus = ReadString(raw, "geometry_status");
                element.m_geometryAssetVerified = raw.HasMember("geometry_asset_verified")
                    && raw["geometry_asset_verified"].IsBool() && raw["geometry_asset_verified"].GetBool();
                element.m_reinforcementGeometryUri = ReadString(raw, "reinforcement_geometry_uri");
                element.m_reinforcementStatus = ReadString(raw, "reinforcement_status");
                element.m_reinforcementAssetVerified = raw.HasMember("reinforcement_asset_verified")
                    && raw["reinforcement_asset_verified"].IsBool() && raw["reinforcement_asset_verified"].GetBool();
                element.m_spawnableAssetUri = ReadString(raw, "spawnable_asset_uri");
                element.m_spawnableBindingStatus = ReadString(raw, "spawnable_binding_status");
                element.m_spawnableAssetVerified = raw.HasMember("spawnable_asset_verified")
                    && raw["spawnable_asset_verified"].IsBool() && raw["spawnable_asset_verified"].GetBool();
                element.m_spawnableRootEntityIndex = ReadUint(raw, "spawnable_root_entity_index", 0);
                element.m_spawnableRootEntityIndexVerified = raw.HasMember("spawnable_root_entity_index_verified")
                    && raw["spawnable_root_entity_index_verified"].IsBool()
                    && raw["spawnable_root_entity_index_verified"].GetBool();
                if (raw.HasMember("spawn_transform") && raw["spawn_transform"].IsObject())
                {
                    const rapidjson::Value& transform = raw["spawn_transform"];
                    element.m_spawnTransformVerified = transform.HasMember("verified")
                        && transform["verified"].IsBool() && transform["verified"].GetBool();
                    if (transform.HasMember("translation_m") && transform["translation_m"].IsArray())
                    {
                        for (const rapidjson::Value& value : transform["translation_m"].GetArray())
                        {
                            if (value.IsNumber() && std::isfinite(value.GetDouble()))
                            {
                                element.m_spawnTranslationMetres.push_back(static_cast<float>(value.GetDouble()));
                            }
                        }
                    }
                    if (transform.HasMember("rotation_quaternion_xyzw") && transform["rotation_quaternion_xyzw"].IsArray())
                    {
                        for (const rapidjson::Value& value : transform["rotation_quaternion_xyzw"].GetArray())
                        {
                            if (value.IsNumber() && std::isfinite(value.GetDouble()))
                            {
                                element.m_spawnRotationQuaternionXyzw.push_back(static_cast<float>(value.GetDouble()));
                            }
                        }
                    }
                    if (transform.HasMember("scale") && transform["scale"].IsArray())
                    {
                        for (const rapidjson::Value& value : transform["scale"].GetArray())
                        {
                            if (value.IsNumber() && std::isfinite(value.GetDouble()))
                            {
                                element.m_spawnScale.push_back(static_cast<float>(value.GetDouble()));
                            }
                        }
                    }
                }
                element.m_sourceReferences = ReadStringArray(raw, "source_references");
                if (raw.HasMember("bounds_m") && raw["bounds_m"].IsArray() && raw["bounds_m"].Size() == 6)
                {
                    bool validBounds = true;
                    for (const rapidjson::Value& bound : raw["bounds_m"].GetArray())
                    {
                        if (!bound.IsNumber() || !std::isfinite(bound.GetDouble()))
                        {
                            validBounds = false;
                            break;
                        }
                        element.m_boundsMetres.push_back(static_cast<float>(bound.GetDouble()));
                    }
                    if (!validBounds)
                    {
                        element.m_boundsMetres.clear();
                    }
                }
                if (!element.m_elementId.empty())
                {
                    m_elementRequests.push_back(AZStd::move(element));
                }
            }
        }

        if (document.HasMember("construction_events") && document["construction_events"].IsArray())
        {
            for (const rapidjson::Value& raw : document["construction_events"].GetArray())
            {
                if (!raw.IsObject())
                {
                    continue;
                }

                EventClip clip;
                clip.m_id = ReadString(raw, "event_id");
                clip.m_elementId = ReadString(raw, "element_id");
                clip.m_phase = ReadString(raw, "phase");
                clip.m_action = ReadString(raw, "action");
                if (clip.m_id.empty() || !raw.HasMember("time_seconds") || !ReadTimeRange(raw["time_seconds"], clip.m_time))
                {
                    AZ_Warning("ASTER.Cinematics", false, "Invalid event record in scene manifest.");
                    ResetManifest();
                    return false;
                }

                if (clip.m_time.m_timed)
                {
                    m_durationSeconds = AZStd::max(m_durationSeconds, clip.m_time.m_end);
                }

                if (raw.HasMember("beats") && raw["beats"].IsArray())
                {
                    for (const rapidjson::Value& rawBeat : raw["beats"].GetArray())
                    {
                        if (!rawBeat.IsObject())
                        {
                            continue;
                        }
                        BeatClip beat;
                        beat.m_id = ReadString(rawBeat, "beat_id");
                        beat.m_animationIntent = ReadString(rawBeat, "animation_intent");
                        beat.m_elementId = ReadString(rawBeat, "interaction_target_element_id");
                        beat.m_actorRoles = ReadStringArray(rawBeat, "actor_roles");
                        beat.m_propTags = ReadStringArray(rawBeat, "prop_tags");
                        beat.m_safetyConstraints = ReadStringArray(rawBeat, "safety_constraints");
                        if (beat.m_id.empty() || !rawBeat.HasMember("time_seconds") || !ReadTimeRange(rawBeat["time_seconds"], beat.m_time))
                        {
                            AZ_Warning("ASTER.Cinematics", false, "Invalid beat record in event %s.", clip.m_id.c_str());
                            ResetManifest();
                            return false;
                        }
                        clip.m_beats.push_back(AZStd::move(beat));
                    }
                }
                m_eventClips.push_back(AZStd::move(clip));
            }
        }

        if (document.HasMember("camera_shots") && document["camera_shots"].IsArray())
        {
            for (const rapidjson::Value& raw : document["camera_shots"].GetArray())
            {
                if (!raw.IsObject())
                {
                    continue;
                }
                CameraShot shot;
                shot.m_id = ReadString(raw, "shot_id");
                shot.m_eventId = ReadString(raw, "event_id");
                shot.m_elementId = ReadString(raw, "target_element_id");
                shot.m_type = ReadString(raw, "shot_type");
                shot.m_framing = ReadString(raw, "framing");
                shot.m_cameraMove = ReadString(raw, "camera_move");
                shot.m_lensMm = ReadFloat(raw, "lens_mm", 35.0f);
                if (shot.m_id.empty() || !raw.HasMember("time_seconds") || !ReadTimeRange(raw["time_seconds"], shot.m_time))
                {
                    AZ_Warning("ASTER.Cinematics", false, "Invalid camera shot record.");
                    ResetManifest();
                    return false;
                }
                m_cameraShots.push_back(AZStd::move(shot));
            }
        }

        if (document.HasMember("worker_actor_requests") && document["worker_actor_requests"].IsArray())
        {
            for (const rapidjson::Value& raw : document["worker_actor_requests"].GetArray())
            {
                if (!raw.IsObject())
                {
                    continue;
                }
                ActorRequest actor;
                actor.m_requestId = ReadString(raw, "request_id");
                actor.m_eventId = ReadString(raw, "event_id");
                actor.m_roleId = ReadString(raw, "role_id");
                actor.m_assetUri = ReadString(raw, "asset_uri");
                actor.m_assetStatus = ReadString(raw, "asset_status");
                actor.m_headcount = ReadUint(raw, "headcount", 1);
                actor.m_clothing = ReadString(raw, "clothing");
                actor.m_characterBuildNotes = ReadString(raw, "character_build_notes");
                actor.m_rigRequirements = ReadString(raw, "rig_requirements");
                if (raw.HasMember("vest_colour") && raw["vest_colour"].IsObject())
                {
                    actor.m_vestColourName = ReadString(raw["vest_colour"], "name");
                    actor.m_vestColourHex = ReadString(raw["vest_colour"], "hex");
                }
                actor.m_ppe = ReadStringArray(raw, "ppe");
                if (!actor.m_requestId.empty() && !actor.m_eventId.empty()
                    && !actor.m_roleId.empty() && actor.m_headcount > 0)
                {
                    m_actorRequests.push_back(AZStd::move(actor));
                }
            }
        }

        const auto loadMachineRequests = [](const rapidjson::Value& rawArray, AZStd::vector<MachineRequest>& output,
                                            const char* idKey, const char* eventKey)
        {
            if (!rawArray.IsArray())
            {
                return;
            }
            for (const rapidjson::Value& raw : rawArray.GetArray())
            {
                if (!raw.IsObject())
                {
                    continue;
                }
                MachineRequest item;
                item.m_requestId = ReadString(raw, idKey);
                item.m_eventId = ReadString(raw, eventKey);
                item.m_machineProfileId = ReadString(raw, "machine_profile_id");
                if (item.m_machineProfileId.empty())
                {
                    item.m_machineProfileId = ReadString(raw, "shared_equipment_id");
                }
                item.m_assetUri = ReadString(raw, "asset_uri");
                item.m_assetStatus = ReadString(raw, "asset_status");
                item.m_quantity = ReadUint(raw, "quantity", 1);
                item.m_movingParts = ReadStringArray(raw, "moving_parts");
                item.m_safeOperatingZone = ReadString(raw, "safe_operating_zone");
                item.m_eventIds = ReadStringArray(raw, "event_ids");
                item.m_siteSetup = raw.IsObject() && raw.HasMember("site_setup") && raw["site_setup"].IsBool()
                    && raw["site_setup"].GetBool();
                if (!item.m_requestId.empty())
                {
                    output.push_back(AZStd::move(item));
                }
            }
        };

        if (document.HasMember("machine_asset_requests"))
        {
            loadMachineRequests(document["machine_asset_requests"], m_machineRequests, "request_id", "event_id");
        }
        if (document.HasMember("shared_equipment_asset_requests")
            && document["shared_equipment_asset_requests"].IsArray())
        {
            for (const rapidjson::Value& raw : document["shared_equipment_asset_requests"].GetArray())
            {
                if (!raw.IsObject())
                {
                    continue;
                }
                SharedEquipmentPlaybackRequest item;
                item.m_equipmentId = ReadString(raw, "shared_equipment_id");
                item.m_assetUri = ReadString(raw, "asset_uri");
                item.m_assetStatus = ReadString(raw, "asset_status");
                item.m_quantity = ReadUint(raw, "quantity", 1);
                const AZStd::vector<AZStd::string> eventIds = ReadStringArray(raw, "event_ids");
                item.m_siteSetup = raw.HasMember("site_setup") && raw["site_setup"].IsBool()
                    && raw["site_setup"].GetBool();
                if (item.m_equipmentId.empty())
                {
                    continue;
                }
                // Site-level shared access/props have no event IDs and remain visible
                // for the entire simulation; event props follow their linked work clip.
                item.m_eventIds = eventIds;
                m_sharedEquipmentRequests.push_back(AZStd::move(item));
            }
        }

        m_loaded = true;
        m_timeSeconds = 0.0f;
        PlaybackNotificationBus::Broadcast(&PlaybackNotifications::OnSceneElementsLoaded, m_elementRequests);
        AZ_TracePrintf("ASTER.Cinematics", "Loaded %zu event clips, %zu elements, %zu camera shots and %zu worker requests from %s. Render gate: %s.\n",
            m_eventClips.size(), m_elementRequests.size(), m_cameraShots.size(), m_actorRequests.size(), manifestPath.c_str(),
            m_renderGateReady ? "ready" : "review required");
        EvaluateAndBroadcast();
        return true;
    }

    void ConstructionPlaybackSystemComponent::SetPlaying(bool playing)
    {
        m_playing = m_loaded && !m_frameSequenceRunning && playing;
        EvaluateAndBroadcast();
    }

    bool ConstructionPlaybackSystemComponent::SetTimeSeconds(float timeSeconds)
    {
        if (!m_loaded || m_frameSequenceRunning || m_captureInFlight || !std::isfinite(timeSeconds) || timeSeconds < 0.0f)
        {
            return false;
        }
        m_timeSeconds = timeSeconds;
        EvaluateAndBroadcast();
        return true;
    }

    bool ConstructionPlaybackSystemComponent::SetFrameIndex(AZ::u64 frameIndex)
    {
        if (m_frameSequenceRunning || m_captureInFlight)
        {
            return false;
        }
        return SetFrameIndexInternal(frameIndex);
    }

    bool ConstructionPlaybackSystemComponent::SetFrameIndexInternal(AZ::u64 frameIndex)
    {
        if (!m_loaded || m_framesPerSecond == 0)
        {
            return false;
        }
        m_timeSeconds = static_cast<float>(static_cast<double>(frameIndex) / static_cast<double>(m_framesPerSecond));
        EvaluateAndBroadcast();
        return true;
    }

    bool ConstructionPlaybackSystemComponent::SetPlaybackSpeed(float speed)
    {
        if (!std::isfinite(speed) || speed < 0.05f || speed > 16.0f)
        {
            return false;
        }
        m_playbackSpeed = speed;
        return true;
    }

    void ConstructionPlaybackSystemComponent::OnTick(float deltaTime, [[maybe_unused]] AZ::ScriptTimePoint time)
    {
        if (!m_loaded || !std::isfinite(deltaTime) || deltaTime <= 0.0f)
        {
            return;
        }

        // Deterministic sequence capture is a two-tick handshake:
        // tick N applies an exact frame time and publishes it to scene consumers;
        // the renderer draws that state; tick N+1 requests the rendered image.
        // The next frame is not applied until Atom confirms the previous readback.
        if (m_frameSequenceRunning)
        {
            if (m_captureInFlight)
            {
                return;
            }
            if (m_frameNeedsApply)
            {
                if (!SetFrameIndexInternal(m_frameSequenceCurrent))
                {
                    CompleteFrameSequence(false, "Could not set the requested simulation frame.");
                    return;
                }
                m_frameNeedsApply = false;
                m_frameReadyToCapture = true;
                return;
            }
            if (m_frameReadyToCapture)
            {
                m_frameReadyToCapture = false;
                CaptureCurrentSequenceFrame();
            }
            return;
        }

        if (!m_playing || m_captureInFlight)
        {
            return;
        }

        m_timeSeconds += deltaTime * m_playbackSpeed;
        if (m_durationSeconds > 0.0f && m_timeSeconds >= m_durationSeconds)
        {
            m_timeSeconds = m_durationSeconds;
            m_playing = false;
        }
        EvaluateAndBroadcast();
    }

    bool ConstructionPlaybackSystemComponent::EvaluateAndBroadcast()
    {
        if (!m_loaded)
        {
            return false;
        }

        PlaybackSnapshot snapshot;
        snapshot.m_timeSeconds = m_timeSeconds;
        snapshot.m_framesPerSecond = m_framesPerSecond;
        snapshot.m_frameIndex = static_cast<AZ::u64>(std::floor(static_cast<double>(m_timeSeconds) * m_framesPerSecond));
        snapshot.m_durationSeconds = m_durationSeconds;
        snapshot.m_renderGateReady = m_renderGateReady;

        AZStd::vector<AZStd::string> activeEventIds;
        for (const EventClip& clip : m_eventClips)
        {
            EventPlaybackState state;
            state.m_eventId = clip.m_id;
            state.m_elementId = clip.m_elementId;
            state.m_phase = clip.m_phase;
            state.m_action = clip.m_action;

            if (!clip.m_time.m_timed)
            {
                state.m_status = "time_unknown";
                snapshot.m_unresolvedEventIds.push_back(clip.m_id);
            }
            else if (m_timeSeconds < clip.m_time.m_start)
            {
                state.m_status = "upcoming";
                state.m_progress = 0.0f;
                snapshot.m_upcomingEventIds.push_back(clip.m_id);
            }
            else if (IsActiveAt(m_timeSeconds, clip.m_time.m_start, clip.m_time.m_end))
            {
                state.m_status = "active";
                const float duration = clip.m_time.m_end - clip.m_time.m_start;
                state.m_progress = duration > 0.0f
                    ? std::clamp((m_timeSeconds - clip.m_time.m_start) / duration, 0.0f, 1.0f)
                    : 1.0f;
                activeEventIds.push_back(clip.m_id);
                if (!clip.m_elementId.empty() && !Contains(snapshot.m_activeElementIds, clip.m_elementId))
                {
                    snapshot.m_activeElementIds.push_back(clip.m_elementId);
                }

                for (const BeatClip& beat : clip.m_beats)
                {
                    if (beat.m_time.m_timed && IsActiveAt(m_timeSeconds, beat.m_time.m_start, beat.m_time.m_end))
                    {
                        snapshot.m_activeBeats.push_back({
                            beat.m_id, clip.m_id, beat.m_animationIntent, beat.m_elementId,
                            beat.m_actorRoles, beat.m_propTags, beat.m_safetyConstraints
                        });
                    }
                }
            }
            else
            {
                state.m_status = "completed";
                state.m_progress = 1.0f;
                snapshot.m_completedEventIds.push_back(clip.m_id);
            }
            snapshot.m_events.push_back(AZStd::move(state));
        }

        for (const ElementSceneRequest& element : m_elementRequests)
        {
            ElementPlaybackState elementState;
            elementState.m_elementId = element.m_elementId;
            elementState.m_progress = 0.0f;
            elementState.m_progressKnown = false;
            elementState.m_visible = true;

            AZ::u32 linkedEvents = 0;
            AZ::u32 resolvedEvents = 0;
            float progressSum = 0.0f;
            bool anyActive = false;
            bool anyCompleted = false;
            bool anyUnknown = false;
            bool allCompleted = true;

            for (const EventClip& clip : m_eventClips)
            {
                if (clip.m_elementId != element.m_elementId)
                {
                    continue;
                }
                ++linkedEvents;
                if (!clip.m_time.m_timed)
                {
                    anyUnknown = true;
                    allCompleted = false;
                    continue;
                }
                if (m_timeSeconds < clip.m_time.m_start)
                {
                    allCompleted = false;
                    ++resolvedEvents;
                    continue;
                }
                if (IsActiveAt(m_timeSeconds, clip.m_time.m_start, clip.m_time.m_end))
                {
                    anyActive = true;
                    allCompleted = false;
                    ++resolvedEvents;
                    const float duration = clip.m_time.m_end - clip.m_time.m_start;
                    progressSum += duration > 0.0f
                        ? std::clamp((m_timeSeconds - clip.m_time.m_start) / duration, 0.0f, 1.0f)
                        : 1.0f;
                    elementState.m_activeEventIds.push_back(clip.m_id);
                }
                else
                {
                    anyCompleted = true;
                    ++resolvedEvents;
                    progressSum += 1.0f;
                }
            }

            if (linkedEvents == 0)
            {
                elementState.m_state = "not_in_schedule";
                elementState.m_visible = true;
                elementState.m_progressKnown = false;
            }
            else if (anyUnknown)
            {
                elementState.m_state = "time_unresolved";
                elementState.m_visible = anyActive || anyCompleted;
                elementState.m_progressKnown = false;
            }
            else if (anyActive)
            {
                elementState.m_state = "active_construction";
                elementState.m_visible = true;
                elementState.m_progressKnown = resolvedEvents == linkedEvents;
                elementState.m_progress = elementState.m_progressKnown
                    ? progressSum / static_cast<float>(linkedEvents) : 0.0f;
            }
            else if (allCompleted)
            {
                elementState.m_state = "all_linked_activities_completed";
                elementState.m_visible = true;
                elementState.m_progressKnown = true;
                elementState.m_progress = 1.0f;
            }
            else
            {
                elementState.m_state = "awaiting_linked_activity";
                elementState.m_visible = false;
                elementState.m_progressKnown = true;
                elementState.m_progress = 0.0f;
            }
            snapshot.m_elementStates.push_back(AZStd::move(elementState));
        }

        for (const CameraShot& shot : m_cameraShots)
        {
            if (Contains(activeEventIds, shot.m_eventId) && shot.m_time.m_timed
                && IsActiveAt(m_timeSeconds, shot.m_time.m_start, shot.m_time.m_end))
            {
                snapshot.m_activeCameraShots.push_back({
                    shot.m_id, shot.m_eventId, shot.m_elementId, shot.m_type,
                    shot.m_framing, shot.m_cameraMove, shot.m_lensMm
                });
            }
        }

        for (const ActorRequest& actor : m_actorRequests)
        {
            if (!Contains(activeEventIds, actor.m_eventId))
            {
                continue;
            }

            // A worker is active only while one of the current task beats
            // explicitly assigns that trade. Do not leave every crew member
            // standing idle for the full parent event.
            AZStd::vector<AZStd::string> activeAnimationIntents;
            for (const EventClip& clip : m_eventClips)
            {
                if (clip.m_id != actor.m_eventId)
                {
                    continue;
                }
                for (const BeatClip& beat : clip.m_beats)
                {
                    if (beat.m_time.m_timed && IsActiveAt(m_timeSeconds, beat.m_time.m_start, beat.m_time.m_end)
                        && Contains(beat.m_actorRoles, actor.m_roleId)
                        && !beat.m_animationIntent.empty())
                    {
                        if (!Contains(activeAnimationIntents, beat.m_animationIntent))
                        {
                            activeAnimationIntents.push_back(beat.m_animationIntent);
                        }
                    }
                }
                break;
            }

            if (activeAnimationIntents.empty())
            {
                continue;
            }

            snapshot.m_activeActors.push_back({
                actor.m_requestId, actor.m_eventId, actor.m_roleId,
                actor.m_assetUri, actor.m_assetStatus, actor.m_headcount,
                actor.m_clothing, actor.m_vestColourName, actor.m_vestColourHex,
                actor.m_ppe, actor.m_characterBuildNotes, actor.m_rigRequirements,
                activeAnimationIntents
            });
        }

        const auto isMachineActive = [&activeEventIds](const MachineRequest& machine)
        {
            if (machine.m_siteSetup || machine.m_eventId == "SITE_SETUP")
            {
                return true;
            }
            for (const AZStd::string& eventId : machine.m_eventIds)
            {
                if (Contains(activeEventIds, eventId))
                {
                    return true;
                }
            }
            return false;
        };

        for (const MachineRequest& machine : m_machineRequests)
        {
            if (isMachineActive(machine))
            {
                snapshot.m_activeMachines.push_back({
                    machine.m_requestId, machine.m_eventId, machine.m_machineProfileId,
                    machine.m_assetUri, machine.m_assetStatus, machine.m_quantity,
                    machine.m_movingParts, machine.m_safeOperatingZone, machine.m_siteSetup
                });
            }
        }
        for (const SharedEquipmentPlaybackRequest& prop : m_sharedEquipmentRequests)
        {
            const bool active = prop.m_siteSetup || prop.m_eventIds.empty()
                || AZStd::any_of(prop.m_eventIds.begin(), prop.m_eventIds.end(),
                    [&activeEventIds](const AZStd::string& eventId) { return Contains(activeEventIds, eventId); });
            if (active)
            {
                snapshot.m_activeSharedEquipment.push_back({
                    prop.m_equipmentId, prop.m_assetUri, prop.m_assetStatus, prop.m_quantity
                });
            }
        }

        PlaybackNotificationBus::Broadcast(&PlaybackNotifications::OnPlaybackStateChanged, snapshot);
        return true;
    }

    bool ConstructionPlaybackSystemComponent::CaptureScreenshot(const AZStd::string& outputPath)
    {
        if (m_frameSequenceRunning || !m_renderGateReady)
        {
            PlaybackNotificationBus::Broadcast(
                &PlaybackNotifications::OnFrameCaptureCompleted, false,
                AZStd::string("Final capture is blocked until the scene manifest passes asset and engineering-geometry assembly gates."));
            return false;
        }
        return CaptureScreenshotInternal(outputPath);
    }

    bool ConstructionPlaybackSystemComponent::CaptureScreenshotInternal(const AZStd::string& outputPath)
    {
        if (!m_loaded || m_captureInFlight || outputPath.empty())
        {
            return false;
        }
        const auto endsWith = [&outputPath](const char* suffix)
        {
            const size_t suffixLength = std::char_traits<char>::length(suffix);
            return outputPath.size() >= suffixLength
                && outputPath.compare(outputPath.size() - suffixLength, suffixLength, suffix) == 0;
        };
        const bool supportedSuffix = endsWith(".ppm") || endsWith(".PPM") || endsWith(".dds") || endsWith(".DDS");
        if (!supportedSuffix)
        {
            PlaybackNotificationBus::Broadcast(
                &PlaybackNotifications::OnFrameCaptureCompleted, false,
                AZStd::string("Atom FrameCaptureBus in the supplied O3DE source supports PPM and DDS output."));
            return false;
        }

        AZ::Render::FrameCaptureOutcome outcome;
        AZ::Render::FrameCaptureRequestBus::BroadcastResult(
            outcome,
            &AZ::Render::FrameCaptureRequestBus::Events::CaptureScreenshot,
            outputPath);

        if (!outcome.IsSuccess())
        {
            PlaybackNotificationBus::Broadcast(
                &PlaybackNotifications::OnFrameCaptureCompleted, false,
                outcome.GetError().m_errorMessage);
            return false;
        }

        m_captureInFlight = true;
        AZ::Render::FrameCaptureNotificationBus::Handler::BusConnect(outcome.GetValue());
        return true;
    }

    bool ConstructionPlaybackSystemComponent::BeginFrameSequence(
        const AZStd::string& outputDirectory, const AZ::u64 startFrame,
        const AZ::u64 endFrame, const AZStd::string& filenamePrefix)
    {
        if (!m_loaded || !m_renderGateReady || m_frameSequenceRunning || m_captureInFlight
            || outputDirectory.empty() || filenamePrefix.empty() || endFrame < startFrame
            || (endFrame - startFrame) > 2000000)
        {
            return false;
        }

        const bool safePrefix = AZStd::all_of(filenamePrefix.begin(), filenamePrefix.end(), [](unsigned char value)
        {
            return std::isalnum(value) || value == '_' || value == '-';
        });
        if (!safePrefix)
        {
            AZ_Warning("ASTER.Cinematics", false, "Frame sequence prefix may contain only letters, digits, '_' and '-'.");
            return false;
        }

        bool canCapture = false;
        AZ::Render::FrameCaptureRequestBus::BroadcastResult(
            canCapture, &AZ::Render::FrameCaptureRequestBus::Events::CanCapture);
        if (!canCapture)
        {
            AZ_Warning("ASTER.Cinematics", false, "Atom frame capture is unavailable in the active renderer.");
            return false;
        }

        try
        {
            std::filesystem::create_directories(outputDirectory.c_str());
        }
        catch (const std::filesystem::filesystem_error& error)
        {
            AZ_Warning("ASTER.Cinematics", false, "Cannot create frame output directory: %s", error.what());
            return false;
        }

        m_playing = false;
        m_frameSequenceDirectory = outputDirectory;
        m_frameSequencePrefix = filenamePrefix;
        m_frameSequenceStart = startFrame;
        m_frameSequenceEnd = endFrame;
        m_frameSequenceCurrent = startFrame;
        m_frameSequenceCaptured = 0;
        m_frameSequenceRunning = true;
        m_frameNeedsApply = true;
        m_frameReadyToCapture = false;

        PlaybackNotificationBus::Broadcast(
            &PlaybackNotifications::OnFrameSequenceProgress, m_frameSequenceCurrent, m_frameSequenceCaptured,
            m_frameSequenceEnd - m_frameSequenceStart + 1);
        return true;
    }

    void ConstructionPlaybackSystemComponent::CancelFrameSequence()
    {
        if (!m_frameSequenceRunning)
        {
            return;
        }
        CompleteFrameSequence(false, "Frame sequence capture was cancelled by the caller.");
    }

    bool ConstructionPlaybackSystemComponent::CaptureCurrentSequenceFrame()
    {
        std::ostringstream filename;
        filename << m_frameSequenceDirectory.c_str() << std::filesystem::path::preferred_separator
                 << m_frameSequencePrefix.c_str() << "_" << std::setw(6) << std::setfill('0')
                 << m_frameSequenceCurrent << ".ppm";
        if (!CaptureScreenshotInternal(filename.str().c_str()))
        {
            CompleteFrameSequence(false, "Atom screenshot request failed while capturing a frame.");
            return false;
        }
        return true;
    }

    void ConstructionPlaybackSystemComponent::CompleteFrameSequence(bool success, const AZStd::string& message)
    {
        const AZStd::string outputDirectory = m_frameSequenceDirectory;
        m_frameSequenceRunning = false;
        m_frameNeedsApply = false;
        m_frameReadyToCapture = false;
        m_playing = false;
        PlaybackNotificationBus::Broadcast(
            &PlaybackNotifications::OnFrameSequenceCompleted, success, outputDirectory, message);
    }

    void ConstructionPlaybackSystemComponent::OnFrameCaptureFinished(
        AZ::Render::FrameCaptureResult result, const AZStd::string& info)
    {
        AZ::Render::FrameCaptureNotificationBus::Handler::BusDisconnect();
        m_captureInFlight = false;
        const bool success = result == AZ::Render::FrameCaptureResult::Success;
        PlaybackNotificationBus::Broadcast(&PlaybackNotifications::OnFrameCaptureCompleted, success, info);

        if (!m_frameSequenceRunning)
        {
            return;
        }
        if (!success)
        {
            CompleteFrameSequence(false, info);
            return;
        }

        ++m_frameSequenceCaptured;
        const AZ::u64 totalFrames = m_frameSequenceEnd - m_frameSequenceStart + 1;
        PlaybackNotificationBus::Broadcast(
            &PlaybackNotifications::OnFrameSequenceProgress, m_frameSequenceCurrent,
            m_frameSequenceCaptured, totalFrames);

        if (m_frameSequenceCurrent >= m_frameSequenceEnd)
        {
            CompleteFrameSequence(true, "All deterministic PPM frames captured. Mux the numbered sequence locally to create the MP4.");
            return;
        }

        ++m_frameSequenceCurrent;
        m_frameNeedsApply = true;
        m_frameReadyToCapture = false;
    }
} // namespace ASTER::Cinematic
