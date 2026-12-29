//! Scripts other programs give BAE: `bae -r file.jsx`, `bae -s "…"`, and on a Mac `DoScriptFile`
//! and `DoScript` ([`super::handed_scripts`]). One after another, and none while a dialog is
//! open or BAE renders or saves: they wait. The log and the step in the activity log say where a
//! script came from.

use bae_platform::cli::Script;
use bae_ui::{Invocation, tr};

use super::Shell;

/// A script that waits for its turn.
#[derive(Debug)]
pub(super) struct Waiting {
    script: Script,
    /// The program that waits for what it comes to.
    #[cfg(target_os = "macos")]
    asked: Option<super::handed_scripts::Asked>,
}

impl From<Script> for Waiting {
    fn from(script: Script) -> Self {
        Self {
            script,
            #[cfg(target_os = "macos")]
            asked: None,
        }
    }
}

#[cfg(target_os = "macos")]
impl From<super::handed_scripts::Asked> for Waiting {
    fn from(asked: super::handed_scripts::Asked) -> Self {
        Self {
            script: asked.script.clone(),
            asked: Some(asked),
        }
    }
}

/// What the step of `script` is called.
fn step_name(script: &Script) -> String {
    let what = match script {
        Script::File(path) => path.display().to_string(),
        Script::Source(source) => source.chars().take(60).collect(),
    };
    tr("Script from outside: {script}").replace("{script}", &what)
}

/// Runs it as File ▸ Scripts does.
fn invocation(script: &Script) -> Invocation {
    let mut params = match script {
        Script::File(path) => serde_json::json!({ "path": path }),
        Script::Source(source) => serde_json::json!({ "source": source }),
    };
    params["outside"] = step_name(script).into();
    Invocation::with_params(bae_ui_motion::scripts::RUN_INSTALLED, params)
}

impl Shell {
    /// `script` has its turn when nothing else goes on ([`Self::run_outside_scripts`]).
    pub(super) fn take_outside_script(&mut self, script: impl Into<Waiting>) {
        let script = script.into();
        match &script.script {
            Script::File(path) => tracing::info!("a script from outside: {}", path.display()),
            Script::Source(source) => {
                let line = source.trim().lines().next().unwrap_or_default();
                let line: String = line.chars().take(200).collect();
                tracing::info!("a script from outside, as text: {line}");
            }
        }
        self.outside_scripts.push_back(script);
        self.request_redraw();
    }

    /// Runs the next one, if BAE is free for it.
    pub(super) fn run_outside_scripts(&mut self) {
        if self.outside_scripts.is_empty() || self.view.is_none() || self.busy().is_some() {
            return;
        }
        self.workspace.dismiss_home();
        if self.workspace.modal_open(self.app.resources()) {
            return;
        }
        let Some(next) = self.outside_scripts.pop_front() else {
            return;
        };
        #[cfg(target_os = "macos")]
        if let Some(asked) = next.asked {
            let came_to = self.run_asked(&next.script);
            asked.answer(came_to);
            self.request_redraw();
            return;
        }
        self.pending.push(invocation(&next.script));
        // (The one after it looks again in the next frame.)
        self.request_redraw();
    }

    /// Runs a script another program waits for, in the main engine as After Effects does
    /// (`DoScript`), and says what it comes to.
    #[cfg(target_os = "macos")]
    fn run_asked(&mut self, script: &Script) -> Result<String, String> {
        use bae_ui::dialog::{Alert, AlertKind};
        let mut params = serde_json::json!({ "session": "main", "outside": step_name(script) });
        match script {
            Script::Source(source) => params["source"] = serde_json::json!(source),
            Script::File(path) => {
                let read = std::fs::read_to_string(path);
                let source = read.map_err(|e| format!("{}: {e}", path.display()))?;
                params["source"] = serde_json::json!(source);
                params["file"] = serde_json::json!(path);
                params["name"] = serde_json::json!(path.file_name().map(|n| n.to_string_lossy()));
            }
        }
        let inv = Invocation::with_params(bae_script::RUN_SCRIPT, params);
        let (outcome, output) = self.document.run_with_output(&inv);
        if matches!(outcome, super::Outcome::Changed) {
            if let Some(menu) = &mut self.menu {
                menu.set_undo_state(self.document.undo_state());
            }
            self.request_redraw();
        }
        let report: bae_script::ScriptReport =
            serde_json::from_value(output).map_err(|e| e.to_string())?;
        for alert in &report.alerts {
            let alert = Alert::ok(AlertKind::Warning, alert.as_str());
            self.workspace.alert(super::PendingAlert::new(alert));
        }
        match report.error {
            Some(error) => Err(error),
            None => Ok(bae_cep::bridge::eval_result(Ok(&report.result))),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_step_says_where_the_script_came_from() {
        let file = Script::File("/work/a b.jsx".into());
        let run = invocation(&file);
        assert_eq!(run.params["path"], "/work/a b.jsx");
        let name = run.params["outside"].as_str().unwrap();
        assert!(name.ends_with("/work/a b.jsx"), "{name}");
        let run = invocation(&Script::Source("x".repeat(99)));
        assert_eq!(run.params["source"].as_str().unwrap().len(), 99);
        let name = run.params["outside"].as_str().unwrap();
        assert!(
            name.ends_with(&"x".repeat(60)) && !name.contains(&"x".repeat(61)),
            "{name}"
        );
    }
}
