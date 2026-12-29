//! A parameter of data only this plug-in can read (arbitrary data), a number in a handle of
//! the host's: what its stream's value is while a frame is drawn and while the user changes
//! something, and what comes of another written to it.

use std::ffi::c_void;
use std::mem::zeroed;

use after_effects_sys as ae;

use crate::{Ask, call};

const S: &str = "AEGP Stream Suite";
/// What it is at first.
const FIRST: i32 = 7;

/// A handle with `value` in it.
unsafe fn made(i: &ae::PF_InData, value: i32) -> ae::PF_ArbitraryH {
    // SAFETY: the host's functions; the handle is as large as what is written.
    unsafe {
        let u = &*i.utils;
        let h = u.host_new_handle.expect("there")(4);
        u.host_lock_handle.expect("there")(h)
            .cast::<i32>()
            .write(value);
        u.host_unlock_handle.expect("there")(h);
        h.cast()
    }
}

/// What is in one of these.
unsafe fn number(i: &ae::PF_InData, h: ae::PF_ArbitraryH) -> Option<i32> {
    if h.is_null() {
        return None;
    }
    // SAFETY: a handle of `made`, or a copy of one.
    unsafe {
        let u = &*i.utils;
        let at = u.host_lock_handle.expect("there")(h.cast()).cast::<i32>();
        let value = (!at.is_null()).then(|| at.read());
        u.host_unlock_handle.expect("there")(h.cast());
        value
    }
}

/// Adds the parameter.
pub unsafe fn add(i: &ae::PF_InData, id: usize, name: &std::ffi::CStr) {
    // SAFETY: all-zero is a definition; the union's member is this kind's.
    unsafe {
        let mut def: ae::PF_ParamDef = zeroed();
        def.uu.id = id as _;
        def.param_type = ae::PF_Param_ARBITRARY_DATA as _;
        for (to, from) in def.name_do_not_use_directly.iter_mut().zip(name.to_bytes()) {
            *to = *from as _;
        }
        def.u.arb_d.id = 1;
        def.u.arb_d.dephault = made(i, FIRST);
        i.inter.add_param.expect("a host has it")(i.effect_ref, -1, &mut def);
    }
}

/// PF_Cmd_ARBITRARY_CALLBACK.
pub unsafe fn callback(i: &ae::PF_InData, extra: *mut c_void) -> i32 {
    // SAFETY: the host's struct for the function it names.
    unsafe {
        let e = &mut *extra.cast::<ae::PF_ArbParamsExtra>();
        match e.which_function as u32 {
            f if f == ae::PF_Arbitrary_NEW_FUNC as u32 => {
                *e.u.new_func_params.arbPH = made(i, FIRST);
            }
            f if f == ae::PF_Arbitrary_DISPOSE_FUNC as u32 => {
                let h = e.u.dispose_func_params.arbH;
                (*i.utils).host_dispose_handle.expect("there")(h.cast());
            }
            f if f == ae::PF_Arbitrary_COPY_FUNC as u32 => {
                let p = &e.u.copy_func_params;
                *p.dst_arbPH = made(i, number(i, p.src_arbH).unwrap_or(0));
            }
            f if f == ae::PF_Arbitrary_FLAT_SIZE_FUNC as u32 => {
                *e.u.flat_size_func_params.flat_data_sizePLu = 4;
            }
            f if f == ae::PF_Arbitrary_FLATTEN_FUNC as u32 => {
                let p = &e.u.flatten_func_params;
                let value = number(i, p.arbH).unwrap_or(0);
                p.flat_dataPV.cast::<i32>().write_unaligned(value);
            }
            f if f == ae::PF_Arbitrary_UNFLATTEN_FUNC as u32 => {
                let p = &e.u.unflatten_func_params;
                *p.arbPH = made(i, p.flat_dataPV.cast::<i32>().read_unaligned());
            }
            f if f == ae::PF_Arbitrary_INTERP_FUNC as u32 => {
                let p = &e.u.interp_func_params;
                *p.interpPH = made(i, number(i, p.left_arbH).unwrap_or(0));
            }
            f if f == ae::PF_Arbitrary_COMPARE_FUNC as u32 => {
                let p = &e.u.compare_func_params;
                let same = number(i, p.a_arbH) == number(i, p.b_arbH);
                *p.compareP = match same {
                    true => ae::PF_ArbCompare_EQUAL,
                    false => ae::PF_ArbCompare_NOT_EQUAL,
                } as _;
            }
            _ => {}
        }
        0
    }
}

/// The parameter's value as the command is told of it: its handle, and what is in it.
unsafe fn told(
    i: &ae::PF_InData,
    params: ae::PF_ParamList,
    index: usize,
) -> (ae::PF_ArbitraryH, Option<i32>) {
    // SAFETY: the host's list where the command has one; what is checked out is given back
    // once it was read.
    unsafe {
        if !params.is_null() {
            let h = (**params.add(index)).u.arb_d.value;
            return (h, number(i, h));
        }
        let mut def: ae::PF_ParamDef = zeroed();
        let (time, step, scale) = (i.current_time, i.time_step, i.time_scale);
        let out = i.inter.checkout_param.expect("there");
        out(i.effect_ref, index as _, time, step, scale, &mut def);
        let h = def.u.arb_d.value;
        let value = number(i, h);
        i.inter.checkin_param.expect("there")(i.effect_ref, &mut def);
        (h, value)
    }
}

/// # Safety
/// Called in a command of an AE host; `params` is its list, or null where it has none.
pub unsafe fn ask(a: &Ask, params: ae::PF_ParamList, index: usize) {
    let writes = a.is("USER_CHANGED_PARAM 22");
    let reads = [
        "SMART_PRE_RENDER 1 1.000",
        "SMART_RENDER 1 1.000",
        "USER_CHANGED_PARAM 2",
    ];
    if !writes && !reads.iter().any(|when| a.when == *when) {
        return;
    }
    // SAFETY: the host's suites and handles; out values are locals.
    unsafe {
        let i = &*a.i;
        let own: Option<&ae::AEGP_PFInterfaceSuite1> = a.suite(ae::kAEGPPFInterfaceSuite, 1);
        let effects: Option<&ae::AEGP_EffectSuite4> =
            a.suite(ae::kAEGPEffectSuite, ae::kAEGPEffectSuiteVersion4 as u32);
        let streams: Option<&ae::AEGP_StreamSuite5> =
            a.suite(ae::kAEGPStreamSuite, ae::kAEGPStreamSuiteVersion5 as u32);
        let (Some(own), Some(effects), Some(streams)) = (own, effects, streams) else {
            return;
        };
        let (mut effect, mut stream) = (std::ptr::null_mut(), std::ptr::null_mut());
        call!(
            own,
            AEGP_GetNewEffectForEffect(a.id(), i.effect_ref, &mut effect)
        );
        let e = call!(
            streams,
            AEGP_GetNewEffectStreamByIndex(a.id(), effect, index as _, &mut stream)
        );
        a.note(S, "own data: its stream", e, !stream.is_null());
        if stream.is_null() {
            return;
        }
        let mut kind = -7;
        let e = call!(streams, AEGP_GetStreamType(stream, &mut kind));
        a.note(S, "own data: its type", e, kind);
        let now = ae::A_Time {
            value: i.current_time,
            scale: i.time_scale.max(1),
        };
        let mode = ae::AEGP_LTimeMode_LayerTime as ae::AEGP_LTimeMode;
        let get = |about: &str| {
            let mut v: ae::AEGP_StreamValue2 = zeroed();
            let e = call!(
                streams,
                AEGP_GetNewStreamValue(a.id(), stream, mode, &now, 0, &mut v)
            );
            let h: ae::PF_ArbitraryH = v.val.arbH.cast();
            let (parameters, value) = told(i, params, index);
            let said = format!(
                "{:?}, the parameter {value:?}, the same handle {}",
                number(i, h),
                h == parameters
            );
            a.note(S, about, e, said);
            v
        };
        let mut v = get("own data: its value");
        if writes {
            let h: ae::PF_ArbitraryH = v.val.arbH.cast();
            // The one it got, changed but not given back; then one of its own.
            if !h.is_null() {
                let u = &*i.utils;
                u.host_lock_handle.expect("there")(h.cast())
                    .cast::<i32>()
                    .write(41);
                u.host_unlock_handle.expect("there")(h.cast());
                let mut again = get("own data: its value after the one it got was changed");
                call!(streams, AEGP_DisposeStreamValue(&mut again));
            }
            let mut new: ae::AEGP_StreamValue2 = zeroed();
            new.streamH = stream;
            new.val.arbH = made(i, 42).cast();
            let e = call!(streams, AEGP_SetStreamValue(a.id(), stream, &mut new));
            a.note(S, "own data: AEGP_SetStreamValue", e, "");
            let mut then = get("own data: its value then");
            call!(streams, AEGP_DisposeStreamValue(&mut then));
        }
        let e = call!(streams, AEGP_DisposeStreamValue(&mut v));
        a.note(S, "own data: AEGP_DisposeStreamValue", e, "");
        call!(streams, AEGP_DisposeStream(stream));
        call!(effects, AEGP_DisposeEffect(effect));
    }
}
