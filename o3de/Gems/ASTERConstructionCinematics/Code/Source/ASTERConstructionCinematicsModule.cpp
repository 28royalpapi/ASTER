/*
 * ASTER Construction Cinematics O3DE Gem module.
 * Copyright (c) ASTER contributors. SPDX-License-Identifier: Apache-2.0
 */
#include <AzCore/Memory/SystemAllocator.h>
#include <AzCore/Module/Module.h>

#include "ConstructionPlaybackSystemComponent.h"
#include "ConstructionSpawnableSceneBindingComponent.h"

namespace ASTER::Cinematic
{
    class ASTERConstructionCinematicsModule
        : public AZ::Module
    {
    public:
        AZ_RTTI(ASTERConstructionCinematicsModule, "{E1F6B4D0-2B53-45D1-BB2A-6D7E2CBA9B45}", AZ::Module);
        AZ_CLASS_ALLOCATOR(ASTERConstructionCinematicsModule, AZ::SystemAllocator);

        ASTERConstructionCinematicsModule()
            : AZ::Module()
        {
            m_descriptors.insert(m_descriptors.end(), {
                ConstructionPlaybackSystemComponent::CreateDescriptor(),
                ConstructionSpawnableSceneBindingComponent::CreateDescriptor()
            });
        }

        AZ::ComponentTypeList GetRequiredSystemComponents() const override
        {
            return AZ::ComponentTypeList{
                azrtti_typeid<ConstructionPlaybackSystemComponent>(),
                azrtti_typeid<ConstructionSpawnableSceneBindingComponent>()
            };
        }
    };
}

#if defined(O3DE_GEM_NAME)
AZ_DECLARE_MODULE_CLASS(AZ_JOIN(Gem_, O3DE_GEM_NAME), ASTER::Cinematic::ASTERConstructionCinematicsModule)
#else
AZ_DECLARE_MODULE_CLASS(Gem_ASTERConstructionCinematics, ASTER::Cinematic::ASTERConstructionCinematicsModule)
#endif
