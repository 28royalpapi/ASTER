/*
 * ASTER Construction Cinematics - verified O3DE Spawnable scene binder.
 * Copyright (c) ASTER contributors. SPDX-License-Identifier: Apache-2.0
 */
#pragma once

#include "ConstructionPlaybackSystemComponent.h"

#include <AzCore/Asset/AssetBus.h>
#include <AzCore/Asset/AssetCommon.h>
#include <AzCore/Component/Component.h>
#include <AzCore/Math/Transform.h>
#include <AzCore/std/containers/vector.h>
#include <atomic>
#include <AzCore/std/smart_ptr/shared_ptr.h>
#include <AzCore/std/smart_ptr/unique_ptr.h>
#include <AzFramework/Spawnable/Spawnable.h>
#include <AzFramework/Spawnable/SpawnableEntitiesInterface.h>

#include <AtomLyIntegration/CommonFeatures/Mesh/MeshComponentBus.h>

namespace ASTER::Cinematic
{
    //! Instantiates only explicitly verified O3DE .spawnable building-element prefabs.
    //! Geometry is initially hidden and becomes visible when the authoritative 4D
    //! playback state reports that a linked construction activity has begun.
    class ConstructionSpawnableSceneBindingComponent final
        : public AZ::Component
        , private PlaybackNotificationBus::Handler
        , private AZ::Data::AssetBus::MultiHandler
    {
    public:
        AZ_COMPONENT(ConstructionSpawnableSceneBindingComponent, "{C4C80C6B-38D2-4A23-B68B-45C796E57C81}");

        static void Reflect(AZ::ReflectContext* context);
        static void GetProvidedServices(AZ::ComponentDescriptor::DependencyArrayType& provided);
        static void GetIncompatibleServices(AZ::ComponentDescriptor::DependencyArrayType& incompatible);
        static void GetRequiredServices(AZ::ComponentDescriptor::DependencyArrayType& required);
        static void GetDependentServices(AZ::ComponentDescriptor::DependencyArrayType& dependent);

        void Activate() override;
        void Deactivate() override;

    private:
        struct ElementInstance
        {
            ElementSceneRequest m_request;
            AZ::Data::Asset<AzFramework::Spawnable> m_spawnableAsset;
            AZStd::unique_ptr<AzFramework::EntitySpawnTicket> m_ticket;
            AZ::Transform m_worldTransform{AZ::Transform::CreateIdentity()};
            AZStd::vector<AZ::EntityId> m_entityIds;
            bool m_assetLoadQueued{};
            bool m_spawnStarted{};
            bool m_cancelled{};
            std::atomic_bool m_spawnTransformApplied{false};
            bool m_spawned{};
            bool m_visible{};
        };

        void OnSceneElementsLoaded(const AZStd::vector<ElementSceneRequest>& elements) override;
        void OnPlaybackStateChanged(const PlaybackSnapshot& snapshot) override;
        void OnAssetReady(AZ::Data::Asset<AZ::Data::AssetData> asset) override;
        void OnAssetError(AZ::Data::Asset<AZ::Data::AssetData> asset) override;

        void ResetBindings();
        void QueueElementAsset(const AZStd::shared_ptr<ElementInstance>& instance);
        void QueueElementSpawn(const AZStd::shared_ptr<ElementInstance>& instance);
        static void SpawnElement(const AZStd::shared_ptr<ElementInstance>& instance);
        static void SetElementVisibility(ElementInstance& instance, bool visible);
        static bool BuildWorldTransform(const ElementSceneRequest& request, AZ::Transform& output);

        AZStd::vector<AZStd::shared_ptr<ElementInstance>> m_elements;
    };
} // namespace ASTER::Cinematic
