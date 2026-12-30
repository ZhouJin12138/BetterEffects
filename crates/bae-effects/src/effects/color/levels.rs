//! Levels (`ADBE Easy Levels2`) as AE 26.2 renders it.
//!
//! AE keeps RGB's, Red's, Green's, Blue's and Alpha's settings (input black,
//! input white, gamma, output black, output white) in the Histogram data
//! (`param 2`: big-endian floats, five per channel from byte 8); the five
//! controls show the channel Channel selects, so they stand for that one.
//! Red, Green and Blue apply before RGB; Alpha to the alpha.
//!
//! BAE keeps the data as 25 numbers (the five settings of RGB, Red, Green,
//! Blue, Alpha) so that it animates as AE's does, linearly per number. While
//! the data is keyframed it gives every channel's settings, the shown one
//! included (Effect Controls edits it then); otherwise the five controls give
//! the shown channel's, as before.
use crate::catalog::DefBuilder;
use crate::gpu::UniformWriter;
use crate::params::Params;
use crate::target::{EffectTarget, TargetEffect};
pub(crate) use bae_anim::shown_sets::LEVELS as DEFAULT;
use bae_anim::shown_sets::{channels_in, numbers};
use bae_model::{EffectDef, ParamKind, Value};
use bae_render::{Effect, EffectParams, EncodeContext, GpuImage, IRect, RenderEffect, RenderError};

pub(super) const UNIFORM_BYTES: usize = 16 + 10 * 16 + 16;

#[derive(Debug)]
pub(crate) struct Levels(pub EffectDef);

impl Levels {
    pub fn new() -> (Self, Vec<(u32, String)>) {
        let value = |b: DefBuilder, id, name, zh, default| {
            b.slider(
                id,
                name,
                zh,
                default,
                [-10000.0, 10000.0],
                [0.0, 1.0],
                3,
                "none",
            )
        };
        let mut b = DefBuilder::new("ADBE Easy Levels2", "Levels", "Color Correction").popup(
            1,
            "Channel:",
            "通道:",
            1,
            &["RGB", "Red", "Green", "Blue", "Alpha"],
        );
        b.push(
            2,
            "Histogram",
            "直方图",
            ParamKind::ArbitraryData,
            Some(numbers(&[DEFAULT; 5])),
        );
        b = value(b, 3, "Input Black", "输入黑色", 0.0);
        b = value(b, 4, "Input White", "输入白色", 1.0);
        b = b.slider(
            5,
            "Gamma",
            "灰度系数",
            1.0,
            [0.0, 5.0],
            [0.0, 5.0],
            2,
            "none",
        );
        b = value(b, 6, "Output Black", "输出黑色", 0.0);
        b = value(b, 7, "Output White", "输出白色", 1.0);
        let clip = ["On", "Off", "Off for 32 bpc Color"];
        b = b
            .popup(8, "Clip To Output Black", "剪切以输出黑色", 3, &clip)
            .popup(9, "Clip To Output White", "剪切以输出白色", 3, &clip);
        let (mut def, zh) = b.build();
        for p in &mut def.params {
            // AE: the settings live in the Histogram data, which animates;
            // the controls do not.
            if (3..=7).contains(&p.id) {
                p.flags.cannot_animate = true;
                p.flags.cannot_time_vary = true;
            }
        }
        (Self(def), zh)
    }
}

impl Effect for Levels {
    fn def(&self) -> &EffectDef {
        &self.0
    }
    // Whether the Histogram data is keyframed decides where the shown
    // channel's settings come from.
    fn parameter_keys(&self) -> bool {
        true
    }
    fn parameter_ids(&self) -> &'static [u32] {
        &[2]
    }
    /// Unless Alpha is set, or shown: its settings may be the controls'.
    fn keeps_opaque(&self, instance: &RenderEffect) -> bool {
        channels_in(instance.param(2))[4] == DEFAULT
            && matches!(instance.param(1), None | Some(Value::Int(1..=4)))
    }
    fn render(
        &self,
        ctx: &mut EncodeContext<'_>,
        p: &EffectParams<'_>,
        input: &GpuImage,
        roi: IRect,
    ) -> Result<GpuImage, RenderError> {
        self.encode(ctx, p, input, roi)
    }
}

/// Every channel's settings: the Histogram data's, with the shown channel's
/// controls on top unless the data is keyframed.
pub(crate) fn at(p: &Params<'_>) -> [[f64; 5]; 5] {
    let mut c = channels_in(p.raw(2));
    if !p.p.parameter_keys.iter().any(|k| k.id == 2) {
        c[(p.popup(1).clamp(1, 5) - 1) as usize] = [p.f(3), p.f(4), p.f(5), p.f(6), p.f(7)];
    }
    c
}

impl TargetEffect for Levels {
    fn encode(
        &self,
        target: &mut dyn EffectTarget,
        p: &EffectParams<'_>,
        input: &GpuImage,
        roi: IRect,
    ) -> Result<GpuImage, RenderError> {
        // Written for full resolution: run on the input's texels.
        crate::target::in_texel_space(target, p, input, roi, |target, input, roi| {
            self.encode_texels(target, p, input, roi)
        })
    }
}

impl Levels {
    fn encode_texels(
        &self,
        target: &mut dyn EffectTarget,
        p: &EffectParams<'_>,
        input: &GpuImage,
        roi: IRect,
    ) -> Result<GpuImage, RenderError> {
        let roi = roi.intersect(&input.rect);
        let (float, how) = (p.float, p.store());
        let p = Params::new(&self.0, p);
        let c = at(&p);
        if roi.is_empty() || c.iter().all(|v| *v == DEFAULT) {
            return Ok(input.clone());
        }
        let input = crate::common::premultiplied(target, input)?;
        let out = super::output(target, "levels", roi, input.pixel_scale)?;
        // Clip popups: 1 On, 2 Off, 3 Off for 32 bpc Color.
        let clips = |id| u32::from(p.popup(id) == 1 || (p.popup(id) == 3 && !float));
        let mut u = UniformWriter::with_size(UNIFORM_BYTES);
        u.i32s(0, &[roi.x0 - input.rect.x0, roi.y0 - input.rect.y0])
            .u32(8, clips(8))
            .u32(12, clips(9))
            .u32(176, how as u32);
        for (ch, v) in c.iter().enumerate() {
            let v = v.map(|x| x as f32);
            u.f32s(16 + ch * 32, &v[..4]).f32(32 + ch * 32, v[4]);
        }
        super::dispatch(target, "levels", &u, &[&input], &out, roi.size())?;
        Ok(out)
    }
}
