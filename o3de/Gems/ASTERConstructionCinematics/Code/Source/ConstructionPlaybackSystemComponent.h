/*
 * ASTER Construction Cinematics - O3DE runtime bridge.
 * Copyright (c) ASTER contributors. SPDX-License-Identifier: Apache-2.0
 */
#pragma once

#include <AzCore/Component/Component.h>
#include <AzCore/Component/TickBus.h>
#include <AzCore/EBus/EBus.h>
#include <AzCore/Memory/SystemAllocator.h>
#include <AzCore/std/containers/vector.h>
#include <AzCore/JSON/document.h>

#include <Atom/Feature/Utils/FrameCaptureBus.h>

namespace ASTER::Cinematic
{
    struct EventPlaybackState
    {
        AZStd::string m_eventId;
        AZStd::string m_elementId;
        AZStd::string m_phase;
        AZStd::string m_action;
        AZStd::string m_status;
        float m_progress{};
    };

    struct ElementSceneRequest
    {
        AZStd::string m_elementId;
        AZStd::string m_storeyId;
        AZStd::string m_kind;
        AZStd::string m_geometryUri;
        AZStd::string m_geometryStatus;
        bool m_geometryAssetVerified{};
        AZStd::string m_reinforcementGeometryUri;
        AZStd::string m_reinforcementStatus;
        bool m_reinforcementAssetVerified{};
        AZStd::string m_spawnableAssetUri;
        AZStd::string m_spawnableBindingStatus;
        bool m_spawnableAssetVerified{};
        AZ::u32 m_spawnableRootEntityIndex{};
        bool m_spawnableRootEntityIndexVerified{};
        bool m_spawnTransformVerified{};
        AZStd::vector<float> m_spawnTranslationMetres;
        AZStd::vector<float> m_spawnRotationQuaternionXyzw;
        AZStd::vector<float> m_spawnScale;
        AZStd::vector<float> m_boundsMetres;
        AZStd::vector<AZStd::string> m_sourceReferences;
    };

    struct ElementPlaybackState
    {
        AZStd::string m_elementId;
        AZStd::string m_state;
        float m_progress{};
        bool m_progressKnown{};
        bool m_visible{};
        AZStd::vector<AZStd::string> m_activeEventIds;
    };

    struct ActorPlaybackRequest
    {
        AZStd::string m_requestId;
        AZStd::string m_eventId;
        AZStd::string m_roleId;
        AZStd::string m_assetUri;
        AZStd::string m_assetStatus;
        AZ::u32 m_headcount{};
        AZStd::string m_clothing;
        AZStd::string m_vestColourName;
        AZStd::string m_vestColourHex;
        AZStd::vector<AZStd::string> m_ppe;
        AZStd::string m_characterBuildNotes;
        AZStd::string m_rigRequirements;
        AZStd::vector<AZStd::string> m_activeAnimationIntents;
    };

    struct MachinePlaybackRequest
    {
        AZStd::string m_requestId;
        AZStd::string m_eventId;
        AZStd::string m_machineProfileId;
        AZStd::string m_assetUri;
        AZStd::string m_assetStatus;
        AZ::u32 m_quantity{1};
        AZStd::vector<AZStd::string> m_movingParts;
        AZStd::string m_safeOperatingZone;
        bool m_siteSetup{};
    };

    struct BeatPlaybackState
    {
        AZStd::string m_beatId;
        AZStd::string m_eventId;
        AZStd::string m_animationIntent;
        AZStd::string m_elementId;
        AZStd::vector<AZStd::string> m_actorRoles;
        AZStd::vector<AZStd::string> m_propTags;
        AZStd::vector<AZStd::string> m_safetyConstraints;
    };

    struct CameraPlaybackState
    {
        AZStd::string m_shotId;
        AZStd::string m_eventId;
        AZStd::string m_targetElementId;
        AZStd::string m_shotType;
        AZStd::string m_framing;
        AZStd::string m_cameraMove;
        float m_lensMm{};
    };

    struct SharedEquipmentPlaybackRequest
    {
        AZStd::string m_equipmentId;
        AZStd::string m_assetUri;
        AZStd::string m_assetStatus;
        AZ::u32 m_quantity{1};
        AZStd::vector<AZStd::string> m_eventIds;
        bool m_siteSetup{};
    };

    struct PlaybackSnapshot
    {
        float m_timeSeconds{};
        AZ::u64 m_frameIndex{};
        AZ::u32 m_framesPerSecond{24};
        float m_durationSeconds{};
        bool m_renderGateReady{};
        AZStd::vector<EventPlaybackState> m_events;
        AZStd::vector<ElementPlaybackState> m_elementStates;
        AZStd::vector<ActorPlaybackRequest> m_activeActors;
        AZStd::vector<MachinePlaybackRequest> m_activeMachines;
        AZStd::vector<SharedEquipmentPlaybackRequest> m_activeSharedEquipment;
        AZStd::vector<BeatPlaybackState> m_activeBeats;
        AZStd::vector<CameraPlaybackState> m_activeCameraShots;
        AZStd::vector<AZStd::string> m_activeElementIds;
        AZStd::vector<AZStd::string> m_completedEventIds;
        AZStd::vector<AZStd::string> m_upcomingEventIds;
        AZStd::vector<AZStd::string> m_unresolvedEventIds;
    };

    class PlaybackRequests
        : public AZ::EBusTraits
    {
    public:
        static constexpr AZ::EBusAddressPolicy AddressPolicy = AZ::EBusAddressPolicy::Single;
        static constexpr AZ::EBusHandlerPolicy HandlerPolicy = AZ::EBusHandlerPolicy::Single;

        virtual ~PlaybackRequests() = default;
        virtual bool LoadManifest(const AZStd::string& manifestPath) = 0;
        virtual void SetPlaying(bool playing) = 0;
        virtual bool IsPlaying() const = 0;
        virtual bool SetTimeSeconds(float timeSeconds) = 0;
        virtual bool SetFrameIndex(AZ::u64 frameIndex) = 0;
        virtual bool SetPlaybackSpeed(float speed) = 0;
        virtual float GetTimeSeconds() const = 0;
        virtual bool CaptureScreenshot(const AZStd::string& outputPath) = 0;
        virtual bool BeginFrameSequence(const AZStd::string& outputDirectory, AZ::u64 startFrame,
            AZ::u64 endFrame, const AZStd::string& filenamePrefix) = 0;
        virtual void CancelFrameSequence() = 0;
        virtual bool IsFrameSequenceRunning() const = 0;
    };
    using PlaybackRequestBus = AZ::EBus<PlaybackRequests>;

    class PlaybackNotifications
        : public AZ::EBusTraits
    {
    public:
        static constexpr AZ::EBusAddressPolicy AddressPolicy = AZ::EBusAddressPolicy::Single;
        static constexpr AZ::EBusHandlerPolicy HandlerPolicy = AZ::EBusHandlerPolicy::Multiple;

        virtual ~PlaybackNotifications() = default;
        virtual void OnSceneElementsLoaded(const AZStd::vector<ElementSceneRequest>& elements) = 0;
        virtual void OnPlaybackStateChanged(const PlaybackSnapshot& snapshot) = 0;
        virtual void OnFrameCaptureCompleted(bool success, const AZStd::string& message) = 0;
        virtual void OnFrameSequenceProgress(AZ::u64 currentFrame, AZ::u64 capturedFrames, AZ::u64 totalFrames) = 0;
        virtual void OnFrameSequenceCompleted(bool success, const AZStd::string& outputDirectory,
            const AZStd::string& message) = 0;
    };
    using PlaybackNotificationBus = AZ::EBus<PlaybackNotifications>;

    //! One authoritative schedule clock for both Gantt playback and the O3DE scene.
    //! Other Gem components consume PlaybackNotificationBus to bind entities,
    //! character rigs, machine prefabs, camera rails and props.
    class ConstructionPlaybackSystemComponent final
        : public AZ::Component
        , private AZ::TickBus::Handler
        , private PlaybackRequestBus::Handler
        , private AZ::Render::FrameCaptureNotificationBus::Handler
    {
    public:
        AZ_COMPONENT(ConstructionPlaybackSystemComponent, "{A7B7CE84-5311-4E54-AE56-C0A4A0E3FCE4}");

        static void Reflect(AZ::ReflectContext* context);
        static void GetProvidedServices(AZ::ComponentDescriptor::DependencyArrayType& provided);
        static void GetIncompatibleServices(AZ::ComponentDescriptor::DependencyArrayType& incompatible);
        static void GetRequiredServices(AZ::ComponentDescriptor::DependencyArrayType& required);
        static void GetDependentServices(AZ::ComponentDescriptor::DependencyArrayType& dependent);

        void Activate() override;
        void Deactivate() override;

        bool LoadManifest(const AZStd::string& manifestPath) override;
        void SetPlaying(bool playing) override;
        bool IsPlaying() const override { return m_playing; }
        bool SetTimeSeconds(float timeSeconds) override;
        bool SetFrameIndex(AZ::u64 frameIndex) override;
        bool SetPlaybackSpeed(float speed) override;
        float GetTimeSeconds() const override { return m_timeSeconds; }
        bool CaptureScreenshot(const AZStd::string& outputPath) override;
        bool BeginFrameSequence(const AZStd::string& outputDirectory, AZ::u64 startFrame,
            AZ::u64 endFrame, const AZStd::string& filenamePrefix) override;
        void CancelFrameSequence() override;
        bool IsFrameSequenceRunning() const override { return m_frameSequenceRunning; }

    private:
        struct TimeRange
        {
            bool m_timed{};
            float m_start{};
            float m_end{};
        };

        struct BeatClip
        {
            AZStd::string m_id;
            AZStd::string m_animationIntent;
            AZStd::string m_elementId;
            AZStd::vector<AZStd::string> m_actorRoles;
            AZStd::vector<AZStd::string> m_propTags;
            AZStd::vector<AZStd::string> m_safetyConstraints;
            TimeRange m_time;
        };

        struct EventClip
        {
            AZStd::string m_id;
            AZStd::string m_elementId;
            AZStd::string m_phase;
            AZStd::string m_action;
            TimeRange m_time;
            AZStd::vector<BeatClip> m_beats;
        };

        struct CameraShot
        {
            AZStd::string m_id;
            AZStd::string m_eventId;
            AZStd::string m_elementId;
            AZStd::string m_type;
            AZStd::string m_framing;
            AZStd::string m_cameraMove;
            float m_lensMm{};
            TimeRange m_time;
        };

        struct ActorRequest
        {
            AZStd::string m_requestId;
            AZStd::string m_eventId;
            AZStd::string m_roleId;
            AZStd::string m_assetUri;
            AZStd::string m_assetStatus;
            AZ::u32 m_headcount{};
            AZStd::string m_clothing;
            AZStd::string m_vestColourName;
            AZStd::string m_vestColourHex;
            AZStd::vector<AZStd::string> m_ppe;
            AZStd::string m_characterBuildNotes;
            AZStd::string m_rigRequirements;
        };

        struct MachineRequest
        {
            AZStd::string m_requestId;
            AZStd::string m_eventId;
            AZStd::string m_machineProfileId;
            AZStd::string m_assetUri;
            AZStd::string m_assetStatus;
            AZStd::vector<AZStd::string> m_eventIds;
            AZ::u32 m_quantity{1};
            AZStd::vector<AZStd::string> m_movingParts;
            AZStd::string m_safeOperatingZone;
            bool m_siteSetup{};
        };

        void OnTick(float deltaTime, AZ::ScriptTimePoint time) override;
        void OnFrameCaptureFinished(AZ::Render::FrameCaptureResult result, const AZStd::string& info) override;

        bool LoadManifestFromDisk(const AZStd::string& manifestPath);
        bool EvaluateAndBroadcast();
        bool SetFrameIndexInternal(AZ::u64 frameIndex);
        bool CaptureScreenshotInternal(const AZStd::string& outputPath);
        bool CaptureCurrentSequenceFrame();
        void CompleteFrameSequence(bool success, const AZStd::string& message);
        static bool ReadTimeRange(const rapidjson::Value& value, TimeRange& output);
        void ResetManifest();

        AZStd::string m_manifestPath;
        AZStd::vector<EventClip> m_eventClips;
        AZStd::vector<ElementSceneRequest> m_elementRequests;
        AZStd::vector<CameraShot> m_cameraShots;
        AZStd::vector<ActorRequest> m_actorRequests;
        AZStd::vector<MachineRequest> m_machineRequests;
        AZStd::vector<SharedEquipmentPlaybackRequest> m_sharedEquipmentRequests;

        AZ::u32 m_framesPerSecond{24};
        float m_timeSeconds{};
        float m_playbackSpeed{1.0f};
        float m_durationSeconds{};
        bool m_playing{};
        bool m_loaded{};
        bool m_renderGateReady{};
        bool m_captureInFlight{};
        bool m_frameSequenceRunning{};
        bool m_frameNeedsApply{};
        bool m_frameReadyToCapture{};
        AZStd::string m_frameSequenceDirectory;
        AZStd::string m_frameSequencePrefix{"aster_frame"};
        AZ::u64 m_frameSequenceStart{};
        AZ::u64 m_frameSequenceEnd{};
        AZ::u64 m_frameSequenceCurrent{};
        AZ::u64 m_frameSequenceCaptured{};
    };
} // namespace ASTER::Cinematic
