// SPDX-License-Identifier: GPL-2.0-or-later
// From d1native draw.c (see CREDITS-d1native.md): geometry shader that turns a GCN rect list into two triangles.
#include <stdlib.h>
#include "spirv.h"
typedef uint32_t u32;
uint32_t* gcn_rect_gs(u32 mask, size_t* nwords) {
    Spv m;
    spv_init(&m);
    SpvId t_void = spv_void(&m), t_f32 = spv_float(&m, 32), t_v4 = spv_vec(&m, t_f32, 4), t_u32 = spv_uint(&m, 32);
    (void)t_u32;
    SpvId t_arr3 = spv_array(&m, t_v4, 3);
    SpvId blk_in = spv_id(&m), blk_out = spv_id(&m);
    SPV_OP(&m.globals, SpvOpTypeStruct, blk_in, t_v4);
    SPV_OP(&m.globals, SpvOpTypeStruct, blk_out, t_v4);
    SPV_OP(&m.decos, SpvOpDecorate, blk_in, SpvDecorationBlock);
    SPV_OP(&m.decos, SpvOpDecorate, blk_out, SpvDecorationBlock);
    SPV_OP(&m.decos, SpvOpMemberDecorate, blk_in, 0, SpvDecorationBuiltIn, SpvBuiltInPosition);
    SPV_OP(&m.decos, SpvOpMemberDecorate, blk_out, 0, SpvDecorationBuiltIn, SpvBuiltInPosition);
    SpvId t_blk_in3 = spv_array(&m, blk_in, 3);
    uint32_t iface[80];
    int ni = 0;
    SpvId v_in = spv_id(&m), v_out = spv_id(&m);
    SPV_OP(&m.globals, SpvOpVariable, spv_ptr(&m, SpvStorageInput, t_blk_in3), v_in, SpvStorageInput);
    SPV_OP(&m.globals, SpvOpVariable, spv_ptr(&m, SpvStorageOutput, blk_out), v_out, SpvStorageOutput);
    iface[ni++] = v_in;
    iface[ni++] = v_out;
    SpvId a_in[32] = {0}, a_out[32] = {0};
    for (int l = 0; l < 32; l++) {
        if (!(mask & (1u << l))) continue;
        a_in[l] = spv_id(&m);
        a_out[l] = spv_id(&m);
        SPV_OP(&m.globals, SpvOpVariable, spv_ptr(&m, SpvStorageInput, t_arr3), a_in[l], SpvStorageInput);
        SPV_OP(&m.globals, SpvOpVariable, spv_ptr(&m, SpvStorageOutput, t_v4), a_out[l], SpvStorageOutput);
        SPV_OP(&m.decos, SpvOpDecorate, a_in[l], SpvDecorationLocation, l);
        SPV_OP(&m.decos, SpvOpDecorate, a_out[l], SpvDecorationLocation, l);
        iface[ni++] = a_in[l];
        iface[ni++] = a_out[l];
    }
    SpvId fn = spv_id(&m), lbl = spv_id(&m);
    SpvWords* f = &m.funcs;
    SPV_OP(f, SpvOpFunction, t_void, fn, 0, spv_func_type0(&m, t_void));
    SPV_OP(f, SpvOpLabel, lbl);
    SpvId c0 = spv_const_i32(&m, 0), ci[3] = {spv_const_i32(&m, 0), spv_const_i32(&m, 1), spv_const_i32(&m, 2)};
    SpvId pin = spv_ptr(&m, SpvStorageInput, t_v4), pout = spv_ptr(&m, SpvStorageOutput, t_v4);
    // load the three vertices of each value: index 32 = position
    SpvId raw[33][3];
    for (int l = 0; l <= 32; l++) {
        if (l < 32 && !a_in[l]) continue;
        for (int k = 0; k < 3; k++) {
            SpvId p = spv_id(&m), v = spv_id(&m);
            if (l == 32) SPV_OP(f, SpvOpAccessChain, pin, p, v_in, ci[k], c0);
            else SPV_OP(f, SpvOpAccessChain, pin, p, a_in[l], ci[k]);
            SPV_OP(f, SpvOpLoad, t_v4, v, p);
            raw[l][k] = v;
        }
    }
    // The right-angle corner is the vertex opposite the longest edge (screen x/y). The output
    // strip is corner, next, previous, then the fourth corner (next + previous - corner): the
    // original winding is kept, so culling treats both halves like the game's rectangle.
    SpvId t_bool = spv_bool(&m), t_v2 = spv_vec(&m, t_f32, 2), t_bv4 = spv_vec(&m, t_bool, 4);
    SpvId xy[3], len[3];  // len[k] = squared length of the edge opposite vertex k
    for (int k = 0; k < 3; k++) {
        xy[k] = spv_id(&m);
        SPV_OP(f, SpvOpVectorShuffle, t_v2, xy[k], raw[32][k], raw[32][k], 0, 1);
    }
    for (int k = 0; k < 3; k++) {
        SpvId d = spv_id(&m), q = spv_id(&m);
        SPV_OP(f, SpvOpFSub, t_v2, d, xy[(k + 1) % 3], xy[(k + 2) % 3]);
        SPV_OP(f, 148 /*OpDot*/, t_f32, q, d, d);
        len[k] = q;
    }
    SpvId g01 = spv_id(&m), g02 = spv_id(&m), g12 = spv_id(&m), is0 = spv_id(&m), n0 = spv_id(&m), is1 = spv_id(&m);
    SPV_OP(f, SpvOpFOrdGreaterThanEqual, t_bool, g01, len[0], len[1]);
    SPV_OP(f, SpvOpFOrdGreaterThanEqual, t_bool, g02, len[0], len[2]);
    SPV_OP(f, SpvOpLogicalAnd, t_bool, is0, g01, g02);
    SPV_OP(f, SpvOpFOrdGreaterThanEqual, t_bool, g12, len[1], len[2]);
    SPV_OP(f, SpvOpLogicalNot, t_bool, n0, is0);
    SPV_OP(f, SpvOpLogicalAnd, t_bool, is1, n0, g12);
    SpvId b0 = spv_id(&m), b1 = spv_id(&m);
    SPV_OP(f, SpvOpCompositeConstruct, t_bv4, b0, is0, is0, is0, is0);
    SPV_OP(f, SpvOpCompositeConstruct, t_bv4, b1, is1, is1, is1, is1);
    SpvId val[33][4];
    for (int l = 0; l <= 32; l++) {
        if (l < 32 && !a_in[l]) continue;
        // slot j of the strip takes vertex (corner + j) % 3 for j < 3
        for (int j = 0; j < 3; j++) {
            SpvId t12 = spv_id(&m), r = spv_id(&m);
            SPV_OP(f, SpvOpSelect, t_v4, t12, b1, raw[l][(1 + j) % 3], raw[l][(2 + j) % 3]);
            SPV_OP(f, SpvOpSelect, t_v4, r, b0, raw[l][j % 3], t12);
            val[l][j] = r;
        }
        SpvId sum = spv_id(&m), d = spv_id(&m);
        SPV_OP(f, SpvOpFAdd, t_v4, sum, val[l][1], val[l][2]);
        SPV_OP(f, SpvOpFSub, t_v4, d, sum, val[l][0]);
        val[l][3] = d;
    }
    for (int k = 0; k < 4; k++) {
        SpvId p = spv_id(&m);
        SPV_OP(f, SpvOpAccessChain, pout, p, v_out, c0);
        SPV_OP(f, SpvOpStore, p, val[32][k]);
        for (int l = 0; l < 32; l++)
            if (a_out[l]) SPV_OP(f, SpvOpStore, a_out[l], val[l][k]);
        spv_emit0(f, 218);  // OpEmitVertex
    }
    spv_emit0(f, 219);  // OpEndPrimitive
    spv_emit0(f, SpvOpReturn);
    spv_emit0(f, SpvOpFunctionEnd);
    SPV_OP(&m.caps, SpvOpCapability, SpvCapabilityShader);
    SPV_OP(&m.caps, SpvOpCapability, 2 /*Geometry*/);
    SPV_OP(&m.memmodel, SpvOpMemoryModel, 0, 1);
    uint32_t pre[2] = {3 /*Geometry*/, fn};
    spv_string_op(&m.entries, SpvOpEntryPoint, pre, 2, "main", iface, ni);
    SPV_OP(&m.modes, SpvOpExecutionMode, fn, 0 /*Invocations*/, 1);
    SPV_OP(&m.modes, SpvOpExecutionMode, fn, 22 /*InputTriangles*/);
    SPV_OP(&m.modes, SpvOpExecutionMode, fn, 29 /*OutputTriangleStrip*/);
    SPV_OP(&m.modes, SpvOpExecutionMode, fn, 26 /*OutputVertices*/, 4);
    uint32_t* words = spv_finish(&m, nwords);
    spv_free(&m);
    return words;
}
void gcn_free_words(uint32_t* p) { free(p); }
