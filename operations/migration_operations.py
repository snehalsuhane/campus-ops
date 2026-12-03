"""Compatibility operations for migrations independently shipped on both branches."""
from django.db.migrations.operations.models import RenameIndex


class RenameSharedIndex(RenameIndex):
    """Rename once when two historical migration branches contain the same rename."""

    def state_forwards(self, app_label, state):
        indexes = state.models[app_label, self.model_name_lower].options.get('indexes', [])
        if any(index.name == self.new_name for index in indexes):
            return
        super().state_forwards(app_label, state)

    def database_forwards(self, app_label, schema_editor, from_state, to_state):
        model = to_state.apps.get_model(app_label, self.model_name)
        with schema_editor.connection.cursor() as cursor:
            constraints = schema_editor.connection.introspection.get_constraints(
                cursor, model._meta.db_table,
            )
        if self.new_name in constraints:
            return
        super().database_forwards(app_label, schema_editor, from_state, to_state)

    def database_backwards(self, app_label, schema_editor, from_state, to_state):
        indexes = to_state.models[app_label, self.model_name_lower].options.get('indexes', [])
        if any(index.name == self.new_name for index in indexes):
            return
        super().database_backwards(app_label, schema_editor, from_state, to_state)
