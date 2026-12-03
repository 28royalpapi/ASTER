/*
 * ASTER Construction Cinematics - verified O3DE Spawnable scene binder.
 * Copyright (c) ASTER contributors. SPDX-License-Identifier: Apache-2.0
 */
#include "ConstructionSpawnableSceneBindingComponent.h"

#include <AzCore/Asset/AssetManager.h>
#include <AzCore/Component/Entity.h>
#include <AzCore/Math/Quaternion.h>
#include <AzCore/Math/Vector3.h>
#include <AzCore/Serialization/SerializeContext.h>
#include <AzFramework/Components/TransformComponent.h>
#include <AzFramework/Spawnable/SpawnableEntitiesInterface.h>

#include <algorithm>
#include <cmath>

namespace ASTER::Cinematic
{
    void ConstructionSpawnableSceneBindingComponent::Reflect(AZ::ReflectContext* context)
    {
        if (auto* serialize = azrtti_cast<AZ::SerializeContext*>(context))
        {
            serialize->Class<ConstructionSpawnableSceneBindingComponent, AZ::Component>()
                ->Version(1);
        }
    }

    void ConstructionSpawnableSceneBindingComponent::GetProvidedServices(
        AZ::ComponentDescriptor::DependencyArrayType& provided)
    {
        provided.push_back(AZ_CRC_CE("aster_construction_spawnable_scene_binding_service"));
    }

    void ConstructionSpawnableSceneBindingComponent::GetIncompatibleServices(
        AZ::ComponentDescriptor::DependencyArrayType& incompatible)
    {
        incompatible.push_back(AZ_CRC_CE("aster_construction_spawnable_scene_binding_service"));
    }

    void ConstructionSpawnableSceneBindingComponent::GetRequiredServices(
        AZ::ComponentDescriptor::DependencyArrayType&)
    {
    }

    void ConstructionSpawnableSceneBindingComponent::GetDependentServices(
        AZ::ComponentDescriptor::DependencyArrayType&)
    {
    }

    void ConstructionSpawnableSceneBindingComponent::Activate()
    {
        PlaybackNotificationBus::Handler::BusConnect();
    }

    void ConstructionSpawnableSceneBindingComponent::Deactivate()
    {
        PlaybackNotificationBus::Handler::BusDisconnect();
        ResetBindings();
    }

    void ConstructionSpawnableSceneBindingComponent::ResetBindings()
    {
        AZ::Data::AssetBus::MultiHandler::BusDisconnect();

        auto* spawnables = AzFramework::SpawnableEntitiesInterface::Get();
        for (const AZStd::shared_ptr<ElementInstance>& instance : m_elements)
        {
            if (instance && instance->m_ticket && instance->m_ticket->IsValid() && spawnables)
            {
                spawnables->DespawnAllEntities(*instance->m_ticket);
            }
            if (instance)
            {
                instance->m_cancelled = true;
                instance->m_ticket.reset();
                instance->m_entityIds.clear();
                instance->m_spawned = false;
                instance->m_spawnStarted = false;
                instance->m_assetLoadQueued = false;
            }
        }
        m_elements.clear();
    }

    bool ConstructionSpawnableSceneBindingComponent::BuildWorldTransform(
        const ElementSceneRequest& request, AZ::Transform& output)
    {
        if (!request.m_spawnTransformVerified
            || request.m_spawnTranslationMetres.size() != 3
            || request.m_spawnRotationQuaternionXyzw.size() != 4
            || request.m_spawnScale.size() != 3)
        {
            return false;
        }

        const auto& translation = request.m_spawnTranslationMetres;
        const auto& rotation = request.m_spawnRotationQuaternionXyzw;
        const auto& scale = request.m_spawnScale;

        const float quaternionNorm = std::sqrt(
            rotation[0] * rotation[0] + rotation[1] * rotation[1]
            + rotation[2] * rotation[2] + rotation[3] * rotation[3]);
        if (!std::isfinite(quaternionNorm) || std::abs(quaternionNorm - 1.0f) > 1.0e-4f)
        {
            return false;
        }
        if (std::any_of(translation.begin(), translation.end(), [](float value) { return !std::isfinite(value); })
            || std::any_of(scale.begin(), scale.end(), [](float value) { return !std::isfinite(value) || value <= 0.0f; }))
        {
            return false;
        }

        const AZ::Quaternion orientation = AZ::Quaternion::CreateFromVector3AndValue(
            AZ::Vector3(rotation[0], rotation[1], rotation[2]), rotation[3]);
        output = AZ::Transform::CreateFromQuaternionAndTranslation(
            orientation, AZ::Vector3(translation[0], translation[1], translation[2]));
        output.MultiplyByScale(AZ::Vector3(scale[0], scale[1], scale[2]));
        return true;
    }

    void ConstructionSpawnableSceneBindingComponent::OnSceneElementsLoaded(
        const AZStd::vector<ElementSceneRequest>& elements)
    {
        ResetBindings();

        for (const ElementSceneRequest& request : elements)
        {
            // A source GLB/IFC mesh URI is not an O3DE runtime entity prefab.
            // Only a compiled .spawnable with verified import and world transform
            // is permitted to enter this runtime path.
            if (request.m_spawnableBindingStatus != "ready"
                || !request.m_spawnableAssetVerified
                || !request.m_spawnableRootEntityIndexVerified
                || request.m_spawnableAssetUri.empty()
                || request.m_spawnableAssetUri.size() < 10
                || request.m_spawnableAssetUri.substr(request.m_spawnableAssetUri.size() - 10) != ".spawnable")
            {
                AZ_Warning("ASTER.Cinematics", false,
                    "Element '%s' has no verified O3DE .spawnable binding; it will remain a scene-binding review item.",
                    request.m_elementId.c_str());
                continue;
            }

            AZ::Transform worldTransform = AZ::Transform::CreateIdentity();
            if (!BuildWorldTransform(request, worldTransform))
            {
                AZ_Warning("ASTER.Cinematics", false,
                    "Element '%s' has no verified project-space world transform; prefab spawning is blocked.",
                    request.m_elementId.c_str());
                continue;
            }

            auto instance = AZStd::make_shared<ElementInstance>();
            instance->m_request = request;
            instance->m_worldTransform = worldTransform;
            m_elements.push_back(instance);
            // Asset lookup/load is deferred until the first linked construction
            // activity makes this element visible on the authoritative 4D clock.
        }

        AZ_TracePrintf("ASTER.Cinematics",
            "Registered %zu of %zu building-element Spawnable bindings; asset loading is demand-driven by 4D visibility.\\n",
            m_elements.size(), elements.size());
    }

    void ConstructionSpawnableSceneBindingComponent::QueueElementAsset(
        const AZStd::shared_ptr<ElementInstance>& instance)
    {
        if (!instance || instance->m_cancelled || instance->m_assetLoadQueued || instance->m_spawnStarted)
        {
            return;
        }

        AZ::Data::AssetId assetId;
        AZ::Data::AssetCatalogRequestBus::BroadcastResult(
            assetId,
            &AZ::Data::AssetCatalogRequestBus::Events::GetAssetIdByPath,
            instance->m_request.m_spawnableAssetUri.c_str(),
            azrtti_typeid<AzFramework::Spawnable>(),
            false);
        if (!assetId.IsValid())
        {
            AZ_Error("ASTER.Cinematics", false,
                "O3DE asset catalog could not resolve Spawnable '%s' for element '%s'.",
                instance->m_request.m_spawnableAssetUri.c_str(),
                instance->m_request.m_elementId.c_str());
            return;
        }

        instance->m_spawnableAsset.Create(assetId, false);
        instance->m_assetLoadQueued = true;
        // Connect before QueueLoad so a fast asset completion cannot be missed.
        AZ::Data::AssetBus::MultiHandler::BusConnect(assetId);
        instance->m_spawnableAsset.QueueLoad();
        if (instance->m_spawnableAsset.IsReady())
        {
            QueueElementSpawn(instance);
        }
    }

    void ConstructionSpawnableSceneBindingComponent::OnAssetReady(
        AZ::Data::Asset<AZ::Data::AssetData> asset)
    {
        for (const AZStd::shared_ptr<ElementInstance>& instance : m_elements)
        {
            if (instance && instance->m_spawnableAsset.GetId() == asset.GetId())
            {
                QueueElementSpawn(instance);
            }
        }
    }

    void ConstructionSpawnableSceneBindingComponent::OnAssetError(
        AZ::Data::Asset<AZ::Data::AssetData> asset)
    {
        AZ_Error("ASTER.Cinematics", false,
            "O3DE failed to load Spawnable asset %s; linked geometry will not be spawned.",
            asset.GetId().ToString<AZStd::string>().c_str());
    }

    void ConstructionSpawnableSceneBindingComponent::QueueElementSpawn(
        const AZStd::shared_ptr<ElementInstance>& instance)
    {
        if (!instance || instance->m_cancelled || instance->m_spawnStarted || !instance->m_spawnableAsset.IsReady())
        {
            return;
        }
        instance->m_spawnStarted = true;
        AZ::TickBus::QueueFunction([instance]()
        {
            SpawnElement(instance);
        });
    }

    void ConstructionSpawnableSceneBindingComponent::SpawnElement(
        const AZStd::shared_ptr<ElementInstance>& instance)
    {
        if (!instance || instance->m_cancelled || !instance->m_spawnableAsset.IsReady())
        {
            return;
        }

        auto* spawnables = AzFramework::SpawnableEntitiesInterface::Get();
        if (!spawnables)
        {
            AZ_Error("ASTER.Cinematics", false,
                "SpawnableEntitiesInterface is unavailable; cannot instantiate element '%s'.",
                instance->m_request.m_elementId.c_str());
            instance->m_spawnStarted = false;
            return;
        }

        instance->m_ticket = AZStd::make_unique<AzFramework::EntitySpawnTicket>(instance->m_spawnableAsset);
        if (!instance->m_ticket->IsValid())
        {
            AZ_Error("ASTER.Cinematics", false,
                "Could not create an O3DE EntitySpawnTicket for element '%s'.",
                instance->m_request.m_elementId.c_str());
            instance->m_ticket.reset();
            instance->m_spawnStarted = false;
            return;
        }

        AzFramework::SpawnAllEntitiesOptionalArgs spawnArgs;
        const AZ::Transform worldTransform = instance->m_worldTransform;
        const AZ::u32 rootEntityIndex = instance->m_request.m_spawnableRootEntityIndex;
        instance->m_spawnTransformApplied.store(false, std::memory_order_release);
        spawnArgs.m_preInsertionCallback = [worldTransform, rootEntityIndex, instance](
            [[maybe_unused]] AzFramework::EntitySpawnTicket::Id ticketId,
            AzFramework::SpawnableEntityContainerView view)
        {
            if (rootEntityIndex >= view.size())
            {
                AZ_Error("ASTER.Cinematics", false,
                    "Spawnable root entity index %u exceeds the prefab entity count %zu.",
                    rootEntityIndex, view.size());
                return;
            }
            auto rootIterator = view.begin();
            for (AZ::u32 index = 0; index < rootEntityIndex && rootIterator != view.end(); ++index)
            {
                ++rootIterator;
            }
            if (rootIterator == view.end())
            {
                AZ_Error("ASTER.Cinematics", false,
                    "Spawnable root entity index %u could not be iterated for this prefab.",
                    rootEntityIndex);
                return;
            }
            AZ::Entity* rootEntity = *rootIterator;
            if (auto* transform = rootEntity->FindComponent<AzFramework::TransformComponent>())
            {
                transform->SetWorldTM(worldTransform);
                instance->m_spawnTransformApplied.store(true, std::memory_order_release);
            }
            else
            {
                AZ_Error("ASTER.Cinematics", false,
                    "Configured Spawnable root entity %u does not contain a TransformComponent.",
                    rootEntityIndex);
            }
        };

        // Spawnable completion may be delivered from another thread. Copy only
        // entity IDs there, then apply Atom mesh visibility on the O3DE tick thread.
        spawnArgs.m_completionCallback = [instance](
            [[maybe_unused]] AzFramework::EntitySpawnTicket::Id ticketId,
            AzFramework::SpawnableConstEntityContainerView view)
        {
            AZStd::vector<AZ::EntityId> entityIds;
            entityIds.reserve(view.size());
            for (const AZ::Entity* entity : view)
            {
                if (entity)
                {
                    entityIds.push_back(entity->GetId());
                }
            }
            if (!instance->m_spawnTransformApplied.load(std::memory_order_acquire))
            {
                AZ_Error("ASTER.Cinematics", false,
                    "Spawnable root transform was not applied; refusing to expose misplaced geometry for element '%s'.",
                    instance->m_request.m_elementId.c_str());
                if (auto* spawnables = AzFramework::SpawnableEntitiesInterface::Get())
                {
                    if (instance->m_ticket && instance->m_ticket->IsValid())
                    {
                        spawnables->DespawnAllEntities(*instance->m_ticket);
                    }
                }
                return;
            }
            AZ::TickBus::QueueFunction([instance, entityIds = AZStd::move(entityIds)]() mutable
            {
                if (instance->m_cancelled)
                {
                    return;
                }
                instance->m_entityIds = AZStd::move(entityIds);
                instance->m_spawned = true;
                SetElementVisibility(*instance, instance->m_visible);
            });
        };

        spawnables->SpawnAllEntities(*instance->m_ticket, AZStd::move(spawnArgs));
    }

    void ConstructionSpawnableSceneBindingComponent::SetElementVisibility(
        ElementInstance& instance, bool visible)
    {
        instance.m_visible = visible;
        if (!instance.m_spawned)
        {
            return;
        }
        for (const AZ::EntityId& entityId : instance.m_entityIds)
        {
            AZ::Render::MeshComponentRequestBus::Event(
                entityId,
                &AZ::Render::MeshComponentRequestBus::Events::SetVisibility,
                visible);
        }
    }

    void ConstructionSpawnableSceneBindingComponent::OnPlaybackStateChanged(const PlaybackSnapshot& snapshot)
    {
        for (const ElementPlaybackState& state : snapshot.m_elementStates)
        {
            auto found = AZStd::find_if(m_elements.begin(), m_elements.end(),
                [&state](const AZStd::shared_ptr<ElementInstance>& instance)
                {
                    return instance && instance->m_request.m_elementId == state.m_elementId;
                });
            if (found != m_elements.end())
            {
                SetElementVisibility(**found, state.m_visible);
                if (state.m_visible)
                {
                    QueueElementAsset(*found);
                }
            }
        }
    }
} // namespace ASTER::Cinematic
