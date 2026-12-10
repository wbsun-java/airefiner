"""
Main application entry point for AIRefiner.
"""

from dotenv import load_dotenv

from config.config_manager import get_config, load_config
from config.constants import TaskConfiguration
from core.app_manager import ApplicationManager
from ui.console_interface import ConsoleInterface
from utils.logger import LoggerMixin

# Load environment variables from .env file
load_dotenv()


class AIRefinerApp(LoggerMixin):
    """Main application class that coordinates UI and business logic."""

    def __init__(self):
        super().__init__()
        self.app_manager = ApplicationManager()
        self.ui = ConsoleInterface()
        # Set when the user chose "Improve this result further"; consumed on the next pass.
        self._reuse_previous = False

    def run(self):
        try:
            self.logger.info("Starting AIRefiner application")
            self.ui.display_welcome_message()
            load_config()
            self.app_manager.initialize()
            self._main_loop()

        except KeyboardInterrupt:
            self.logger.info("Application interrupted by user")
            self.ui.display_warning("Application interrupted by user")
        except Exception as e:
            self.logger.exception(f"Unexpected error in main application: {e}")
            self.ui.display_error(f"Unexpected error: {e}")
        finally:
            self.ui.display_goodbye_message()
            self.logger.info("AIRefiner application terminated")

    def _main_loop(self):
        tasks = get_config().tasks
        while not self.app_manager.is_exit_requested():
            try:
                if not self.app_manager.selected_model:
                    choice = self._handle_model_selection()
                    if choice == "exit":
                        self.app_manager.exit_application()
                        break
                    elif choice is None:
                        continue
                    self.app_manager.selected_model = choice

                if not self.app_manager.selected_task:
                    task = self.ui.select_task(tasks)
                    if task is None:
                        self.app_manager.selected_model = None
                        continue
                    self.app_manager.selected_task = task

                if not self._handle_text_processing() or not self._handle_post_processing():
                    self.app_manager.reset_state()

            except KeyboardInterrupt:
                self.ui.display_warning("Operation cancelled by user")
                break
            except Exception as e:
                self.logger.exception(f"Error in main loop: {e}")
                self.ui.display_error(f"An error occurred: {e}")
                self.app_manager.reset_state()

    def _handle_model_selection(self):
        available_models = self.app_manager.get_available_models()
        if not available_models:
            self.ui.display_error(
                "No models available. Please check your configuration."
            )
            return "exit"
        return self.ui.select_model(available_models)

    def _handle_text_processing(self) -> bool:
        task_name = self.app_manager.selected_task['name']
        reuse = self._reuse_previous and self.app_manager.can_use_previous_result()
        self._reuse_previous = False

        if reuse:
            text_input = self.app_manager.get_previous_result()
            self.ui.display_previous_result_as_input(text_input)
        else:
            text_input = self.ui.get_text_input(task_name)
        if not text_input:
            return False

        self.ui.display_status("Processing text...", "loading")
        result = self.app_manager.process_text(text_input)
        self.ui.display_result(result)
        return True

    def _handle_post_processing(self) -> bool:
        """
        Offer next steps after a successful result.

        Returns:
            True to continue with the current model & task, False to reset to main menu
        """
        if not self.app_manager.should_refine_further():
            return False
        task_id = self.app_manager.selected_task['id']
        choice = self.ui.get_refine_choice(
            allow_improve=task_id != TaskConfiguration.AUTO_TRANSLATE
        )
        self._reuse_previous = choice == ConsoleInterface.REFINE_IMPROVE
        return choice in (ConsoleInterface.REFINE_IMPROVE, ConsoleInterface.REFINE_NEW_TEXT)


def main():
    app = AIRefinerApp()
    app.run()


if __name__ == "__main__":
    main()
