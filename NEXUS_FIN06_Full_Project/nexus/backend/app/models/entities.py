from datetime import datetime, timezone
from sqlalchemy import Column, String, Integer, Float, Boolean, DateTime, ForeignKey, Text, JSON
from sqlalchemy.orm import relationship
from app.database.session import Base


def utcnow():
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(64), unique=True, index=True, nullable=False)
    full_name = Column(String(120), nullable=False)
    email = Column(String(120), unique=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    role = Column(String(32), nullable=False, default="Investigator")
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=utcnow)


class Bank(Base):
    __tablename__ = "banks"
    id = Column(String(32), primary_key=True)
    name = Column(String(120), nullable=False)
    code = Column(String(32), unique=True, nullable=False)
    country = Column(String(64), default="Synthetic Region")
    created_at = Column(DateTime, default=utcnow)
    accounts = relationship("Account", back_populates="bank", cascade="all, delete-orphan")


class SimulationScenario(Base):
    __tablename__ = "simulation_scenarios"
    id = Column(String(64), primary_key=True)
    name = Column(String(120), nullable=False)
    scenario_type = Column(String(64), nullable=False)
    seed = Column(Integer, nullable=False, default=42)
    config_json = Column(JSON, nullable=False, default=dict)
    status = Column(String(32), default="generated")
    created_at = Column(DateTime, default=utcnow)


class Account(Base):
    __tablename__ = "accounts"
    id = Column(String(64), primary_key=True)
    bank_id = Column(String(32), ForeignKey("banks.id"), nullable=False, index=True)
    scenario_id = Column(String(64), ForeignKey("simulation_scenarios.id"), nullable=True, index=True)
    account_category = Column(String(32), nullable=False)
    display_name = Column(String(120), nullable=False)
    created_at = Column(DateTime, default=utcnow)
    # Strictly isolated from detection engines; used only for evaluation/analytics
    ground_truth_label = Column(String(32), nullable=False, default="legitimate")

    bank = relationship("Bank", back_populates="accounts")
    profile = relationship("AccountProfile", back_populates="account", uselist=False, cascade="all, delete-orphan")
    merchant = relationship("Merchant", back_populates="account", uselist=False, cascade="all, delete-orphan")


class AccountProfile(Base):
    __tablename__ = "account_profiles"
    id = Column(Integer, primary_key=True, index=True)
    account_id = Column(String(64), ForeignKey("accounts.id"), unique=True, nullable=False)
    expected_daily_tx_count = Column(Float, default=3.0)
    expected_avg_amount = Column(Float, default=1500.0)
    expected_in_out_ratio = Column(Float, default=1.0)
    expected_counterparty_diversity = Column(Float, default=0.5)
    business_hours_bias = Column(Float, default=0.75)
    account = relationship("Account", back_populates="profile")


class Merchant(Base):
    __tablename__ = "merchants"
    id = Column(String(64), primary_key=True)
    account_id = Column(String(64), ForeignKey("accounts.id"), unique=True, nullable=False)
    business_name = Column(String(120), nullable=False)
    category = Column(String(64), nullable=False)
    expected_daily_volume = Column(Integer, default=40)
    expected_ticket_size = Column(Float, default=650.0)
    protection_baseline = Column(Float, default=0.85)
    account = relationship("Account", back_populates="merchant")


class Transaction(Base):
    __tablename__ = "transactions"
    id = Column(String(64), primary_key=True)
    scenario_id = Column(String(64), ForeignKey("simulation_scenarios.id"), nullable=False, index=True)
    sender_id = Column(String(64), ForeignKey("accounts.id"), nullable=False, index=True)
    receiver_id = Column(String(64), ForeignKey("accounts.id"), nullable=False, index=True)
    sender_bank_id = Column(String(32), ForeignKey("banks.id"), nullable=False)
    receiver_bank_id = Column(String(32), ForeignKey("banks.id"), nullable=False)
    amount = Column(Float, nullable=False)
    tx_type = Column(String(32), nullable=False)
    timestamp = Column(DateTime, nullable=False, index=True)
    ground_truth_pattern = Column(String(64), default="normal")


class TransactionNetwork(Base):
    __tablename__ = "transaction_networks"
    id = Column(String(64), primary_key=True)
    scenario_id = Column(String(64), ForeignKey("simulation_scenarios.id"), nullable=False, index=True)
    name = Column(String(120), nullable=False)
    member_account_ids = Column(JSON, nullable=False, default=list)
    banks_involved = Column(JSON, nullable=False, default=list)
    network_risk_score = Column(Float, default=0.0)
    risk_category = Column(String(16), default="Low")
    created_at = Column(DateTime, default=utcnow)


class DetectionResult(Base):
    __tablename__ = "detection_results"
    id = Column(String(64), primary_key=True)
    scenario_id = Column(String(64), ForeignKey("simulation_scenarios.id"), nullable=False, index=True)
    account_id = Column(String(64), ForeignKey("accounts.id"), nullable=True, index=True)
    network_id = Column(String(64), ForeignKey("transaction_networks.id"), nullable=True)
    engine_source = Column(String(32), default="NEXUS_UNIFIED")
    initial_risk_score = Column(Float, nullable=False, default=0.0)
    merchant_adjustment = Column(Float, nullable=False, default=0.0)
    final_risk_score = Column(Float, nullable=False, default=0.0)
    risk_category = Column(String(16), nullable=False, default="Low")
    detection_reason = Column(Text, nullable=False)
    supporting_tx_ids = Column(JSON, default=list)
    supporting_paths = Column(JSON, default=list)
    merchant_context = Column(JSON, nullable=True)
    status = Column(String(32), default="Open")
    created_at = Column(DateTime, default=utcnow)
    indicators = relationship("RiskIndicator", back_populates="detection_result", cascade="all, delete-orphan")


class RiskIndicator(Base):
    __tablename__ = "risk_indicators"
    id = Column(Integer, primary_key=True, index=True)
    detection_result_id = Column(String(64), ForeignKey("detection_results.id"), nullable=False)
    indicator_name = Column(String(64), nullable=False)
    observed_value = Column(Float, nullable=False)
    weight = Column(Float, nullable=False)
    contribution = Column(Float, nullable=False)
    explanation = Column(Text, nullable=False)
    detection_result = relationship("DetectionResult", back_populates="indicators")


class InvestigationCase(Base):
    __tablename__ = "investigation_cases"
    id = Column(String(64), primary_key=True)
    alert_id = Column(String(64), ForeignKey("detection_results.id"), nullable=False)
    account_id = Column(String(64), ForeignKey("accounts.id"), nullable=True)
    network_id = Column(String(64), ForeignKey("transaction_networks.id"), nullable=True)
    assigned_to = Column(String(64), nullable=True)
    status = Column(String(32), default="New")
    notes = Column(JSON, default=list)
    created_at = Column(DateTime, default=utcnow)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)


class SimulationResult(Base):
    __tablename__ = "simulation_results"
    id = Column(Integer, primary_key=True, index=True)
    scenario_id = Column(String(64), ForeignKey("simulation_scenarios.id"), nullable=False, index=True)
    method = Column(String(64), nullable=False)
    precision = Column(Float, nullable=False)
    recall = Column(Float, nullable=False)
    false_positive_rate = Column(Float, nullable=False)
    latency_ms = Column(Float, nullable=False)
    confusion_matrix = Column(JSON, nullable=False)
    evaluated_at = Column(DateTime, default=utcnow)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id = Column(Integer, primary_key=True, index=True)
    actor = Column(String(64), nullable=False)
    action = Column(String(64), nullable=False)
    entity_type = Column(String(64), nullable=False)
    entity_id = Column(String(64), nullable=True)
    details = Column(JSON, default=dict)
    timestamp = Column(DateTime, default=utcnow)
