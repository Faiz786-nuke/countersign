"""fraud reports, and room for amounts above 2.1 crore

Revision ID: 0002
Revises: 0001
"""

import sqlalchemy as sa
from alembic import op

revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('fraud_reports',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('payment_id', sa.String(length=64), nullable=False),
    sa.Column('reporter', sa.String(length=80), nullable=False),
    sa.Column('details', sa.String(length=1000), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['payment_id'], ['payments.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('payment_id', 'reporter', name='uq_fraud_reports_payment_reporter')
    )
    op.create_index('ix_fraud_reports_payment_id', 'fraud_reports', ['payment_id'], unique=False)
    # SQLite integers are already 64 bits wide. Changing the column there would mean copying the whole table.
    if op.get_bind().dialect.name != 'sqlite':
        op.alter_column('payments', 'amount_minor', existing_type=sa.Integer(), type_=sa.BigInteger())


def downgrade() -> None:
    if op.get_bind().dialect.name != 'sqlite':
        op.alter_column('payments', 'amount_minor', existing_type=sa.BigInteger(), type_=sa.Integer())
    op.drop_index('ix_fraud_reports_payment_id', table_name='fraud_reports')
    op.drop_table('fraud_reports')
