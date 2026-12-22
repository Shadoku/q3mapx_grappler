# bspc: the Quake III BSP-to-AAS compiler, imported from
# https://github.com/TTimo/bspc (see docs/UPSTREAM.md for the revision).
# The source list mirrors GAME_OBJS in the upstream Makefile.
add_executable(bspc
    _files.c
    aas_areamerging.c
    aas_cfg.c
    aas_create.c
    aas_edgemelting.c
    aas_facemerging.c
    aas_file.c
    aas_gsubdiv.c
    aas_map.c
    aas_prunenodes.c
    aas_store.c
    be_aas_bspc.c
    brushbsp.c
    bspc.c
    csg.c
    glfile.c
    l_bsp_ent.c
    l_bsp_hl.c
    l_bsp_q1.c
    l_bsp_q2.c
    l_bsp_q3.c
    l_bsp_sin.c
    l_cmd.c
    l_log.c
    l_math.c
    l_mem.c
    l_poly.c
    l_qfiles.c
    l_threads.c
    l_utils.c
    leakfile.c
    map.c
    map_hl.c
    map_q1.c
    map_q2.c
    map_q3.c
    map_sin.c
    nodraw.c
    portals.c
    textures.c
    tree.c
    deps/botlib/be_aas_bspq3.c
    deps/botlib/be_aas_cluster.c
    deps/botlib/be_aas_move.c
    deps/botlib/be_aas_optimize.c
    deps/botlib/be_aas_reach.c
    deps/botlib/be_aas_sample.c
    deps/botlib/l_libvar.c
    deps/botlib/l_precomp.c
    deps/botlib/l_script.c
    deps/botlib/l_struct.c
    deps/qcommon/cm_load.c
    deps/qcommon/cm_patch.c
    deps/qcommon/cm_test.c
    deps/qcommon/cm_trace.c
    deps/qcommon/md4.c
    deps/qcommon/unzip.c
)
target_include_directories(bspc PRIVATE . deps)
target_compile_definitions(bspc PRIVATE BSPC Com_Memcpy=memcpy Com_Memset=memset MAC_STATIC= QDECL=)
target_link_libraries(bspc PRIVATE Threads::Threads)
# The sources are old C: they rely on GNU extensions and on -fno-common.
set_target_properties(bspc PROPERTIES C_STANDARD 99 C_EXTENSIONS ON)

if(WIN32)
    target_compile_definitions(bspc PRIVATE WIN32 _CRT_SECURE_NO_WARNINGS)
else()
    target_compile_definitions(bspc PRIVATE LINUX stricmp=strcasecmp)
    target_link_libraries(bspc PRIVATE m)
endif()

if(MSVC)
    target_compile_options(bspc PRIVATE /W3)
else()
    # Upstream builds with -ffast-math; its output has only been checked that way.
    target_compile_options(bspc PRIVATE -fno-common -fno-strict-aliasing -ffast-math)
endif()

install(TARGETS bspc RUNTIME DESTINATION ${CMAKE_INSTALL_BINDIR})
