ly_add_target(
    NAME ${gem_name} ${PAL_TRAIT_MONOLITHIC_DRIVEN_MODULE_TYPE}
    NAMESPACE Gem
    FILES
        Source/ASTERConstructionCinematicsModule.cpp
        Source/ConstructionPlaybackSystemComponent.h
        Source/ConstructionPlaybackSystemComponent.cpp
        Source/ConstructionSpawnableSceneBindingComponent.h
        Source/ConstructionSpawnableSceneBindingComponent.cpp
    INCLUDE_DIRECTORIES
        PUBLIC
            Source
    BUILD_DEPENDENCIES
        PUBLIC
            AZ::AzCore
            AZ::AzFramework
        PRIVATE
            Gem::Atom_Feature_Common
            Gem::AtomLyIntegration_CommonFeatures.Static
)

ly_add_source_properties(
    SOURCES
        Source/ASTERConstructionCinematicsModule.cpp
    PROPERTY COMPILE_DEFINITIONS
        VALUES
            O3DE_GEM_NAME=${gem_name}
            O3DE_GEM_VERSION=${gem_version}
)

ly_create_alias(NAME ${gem_name}.Clients NAMESPACE Gem TARGETS Gem::${gem_name})
