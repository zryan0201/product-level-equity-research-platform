import 'package:flutter/material.dart';

import '../models/dashboard_payload.dart';
import '../theme/app_theme.dart';

class DashboardBackdrop extends StatelessWidget {
  const DashboardBackdrop({super.key, required this.child});

  final Widget child;

  @override
  Widget build(BuildContext context) {
    return Container(
      decoration: const BoxDecoration(
        gradient: LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: <Color>[Color(0xFFF8FBFF), AppTheme.paper, Color(0xFFEFF5FD)],
        ),
      ),
      child: Stack(
        children: <Widget>[
          Positioned(
            top: -140,
            right: -40,
            child: _GlowOrb(
              diameter: 340,
              color: AppTheme.lagoon.withValues(alpha: 0.14),
            ),
          ),
          Positioned(
            left: -90,
            bottom: -140,
            child: _GlowOrb(
              diameter: 300,
              color: AppTheme.seafoam.withValues(alpha: 0.10),
            ),
          ),
          child,
        ],
      ),
    );
  }
}

class PageIntro extends StatelessWidget {
  const PageIntro({
    super.key,
    required this.eyebrow,
    required this.title,
    required this.subtitle,
    this.trailing,
  });

  final String eyebrow;
  final String title;
  final String subtitle;
  final Widget? trailing;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Container(
      padding: const EdgeInsets.all(28),
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(30),
        border: Border.all(color: AppTheme.border),
        gradient: const LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: <Color>[Color(0xFFFFFFFF), Color(0xFFF4F9FF)],
        ),
        boxShadow: <BoxShadow>[
          BoxShadow(
            color: AppTheme.seafoam.withValues(alpha: 0.08),
            blurRadius: 34,
            offset: const Offset(0, 14),
          ),
        ],
      ),
      child: Wrap(
        spacing: 20,
        runSpacing: 20,
        alignment: WrapAlignment.spaceBetween,
        crossAxisAlignment: WrapCrossAlignment.center,
        children: <Widget>[
          ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 700),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: <Widget>[
                Text(
                  eyebrow.toUpperCase(),
                  style: theme.textTheme.labelLarge?.copyWith(
                    color: AppTheme.lagoon,
                    letterSpacing: 1.6,
                  ),
                ),
                const SizedBox(height: 14),
                Text(title, style: theme.textTheme.displaySmall),
                const SizedBox(height: 10),
                Text(subtitle, style: theme.textTheme.bodyLarge),
              ],
            ),
          ),
          ..._maybeChild(trailing),
        ],
      ),
    );
  }
}

class DashboardSectionCard extends StatelessWidget {
  const DashboardSectionCard({
    super.key,
    required this.title,
    required this.child,
    this.subtitle,
    this.trailing,
  });

  final String title;
  final String? subtitle;
  final Widget child;
  final Widget? trailing;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Container(
      padding: const EdgeInsets.all(24),
      decoration: BoxDecoration(
        color: AppTheme.parchment.withValues(alpha: 0.96),
        borderRadius: BorderRadius.circular(28),
        border: Border.all(color: AppTheme.border),
        boxShadow: <BoxShadow>[
          BoxShadow(
            color: AppTheme.seafoam.withValues(alpha: 0.06),
            blurRadius: 26,
            offset: const Offset(0, 14),
          ),
        ],
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: <Widget>[
          Wrap(
            spacing: 16,
            runSpacing: 12,
            alignment: WrapAlignment.spaceBetween,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: <Widget>[
              ConstrainedBox(
                constraints: const BoxConstraints(maxWidth: 560),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: <Widget>[
                    Text(title, style: theme.textTheme.headlineSmall),
                    ..._maybeSubtitle(theme, subtitle),
                  ],
                ),
              ),
              ..._maybeChild(trailing),
            ],
          ),
          const SizedBox(height: 20),
          child,
        ],
      ),
    );
  }
}

class MetricCard extends StatelessWidget {
  const MetricCard({
    super.key,
    required this.label,
    required this.value,
    this.detail,
    this.accent = AppTheme.lagoon,
  });

  final String label;
  final String value;
  final String? detail;
  final Color accent;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Container(
      padding: const EdgeInsets.all(18),
      decoration: BoxDecoration(
        color: accent.withValues(alpha: 0.08),
        borderRadius: BorderRadius.circular(22),
        border: Border.all(color: accent.withValues(alpha: 0.20)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: <Widget>[
          Text(
            value,
            style: theme.textTheme.headlineMedium?.copyWith(
              color: AppTheme.ink,
            ),
          ),
          const SizedBox(height: 8),
          Text(label, style: theme.textTheme.titleMedium),
          if (detail != null) ...<Widget>[
            const SizedBox(height: 6),
            Text(detail!, style: theme.textTheme.bodyMedium),
          ],
        ],
      ),
    );
  }
}

class PillTag extends StatelessWidget {
  const PillTag({
    super.key,
    required this.label,
    this.color = AppTheme.seafoam,
  });

  final String label;
  final Color color;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.10),
        borderRadius: BorderRadius.circular(999),
        border: Border.all(color: color.withValues(alpha: 0.24)),
      ),
      child: Text(
        label,
        style: theme.textTheme.labelLarge?.copyWith(
          color: color == AppTheme.border ? AppTheme.slate : AppTheme.ink,
        ),
      ),
    );
  }
}

class TagList extends StatelessWidget {
  const TagList({super.key, required this.tags, this.limit = 6});

  final List<String> tags;
  final int limit;

  @override
  Widget build(BuildContext context) {
    final visibleTags = tags.take(limit).toList();
    if (visibleTags.isEmpty) {
      return const Text('No tags captured yet.');
    }
    return Wrap(
      spacing: 8,
      runSpacing: 8,
      children: <Widget>[
        for (final tag in visibleTags) PillTag(label: tag),
        if (tags.length > limit)
          PillTag(label: '+${tags.length - limit} more', color: AppTheme.amber),
      ],
    );
  }
}

class StatusBadge extends StatelessWidget {
  const StatusBadge({super.key, required this.label});

  final String label;

  @override
  Widget build(BuildContext context) {
    final normalized = label.replaceAll('_', ' ');
    final color = _colorFor(label.toLowerCase());
    return PillTag(label: normalized, color: color);
  }

  Color _colorFor(String value) {
    if (value.contains('needs')) {
      return AppTheme.terracotta;
    }
    if (value.contains('candidate')) {
      return AppTheme.amber;
    }
    if (value.contains('high') || value.contains('ready')) {
      return AppTheme.lagoon;
    }
    if (value.contains('medium') || value.contains('functional')) {
      return AppTheme.seafoam;
    }
    return AppTheme.border;
  }
}

class ConfidenceBadge extends StatelessWidget {
  const ConfidenceBadge({super.key, required this.label, required this.score});

  final String label;
  final double score;

  @override
  Widget build(BuildContext context) {
    final normalized = label.replaceAll('_', ' ');
    return PillTag(
      label: '$normalized ${score.toStringAsFixed(2)}',
      color: _colorFor(score),
    );
  }

  Color _colorFor(double value) {
    if (value >= 0.8) {
      return AppTheme.lagoon;
    }
    if (value >= 0.6) {
      return AppTheme.amber;
    }
    return AppTheme.terracotta;
  }
}

class DataPoint extends StatelessWidget {
  const DataPoint({super.key, required this.label, required this.value});

  final String label;
  final String value;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return RichText(
      text: TextSpan(
        children: <InlineSpan>[
          TextSpan(
            text: '$label: ',
            style: theme.textTheme.labelLarge?.copyWith(color: AppTheme.ink),
          ),
          TextSpan(
            text: value,
            style: theme.textTheme.bodyMedium?.copyWith(color: AppTheme.slate),
          ),
        ],
      ),
    );
  }
}

class BulletList extends StatelessWidget {
  const BulletList({super.key, required this.items});

  final List<String> items;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    if (items.isEmpty) {
      return Text(
        'No supporting bullets captured yet.',
        style: theme.textTheme.bodyMedium,
      );
    }
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: <Widget>[
        for (final item in items) ...<Widget>[
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: <Widget>[
              Padding(
                padding: const EdgeInsets.only(top: 6, right: 10),
                child: Container(
                  width: 7,
                  height: 7,
                  decoration: const BoxDecoration(
                    color: AppTheme.lagoon,
                    shape: BoxShape.circle,
                  ),
                ),
              ),
              Expanded(child: Text(item, style: theme.textTheme.bodyMedium)),
            ],
          ),
          const SizedBox(height: 10),
        ],
      ],
    );
  }
}

class EmptyStateCard extends StatelessWidget {
  const EmptyStateCard({super.key, required this.message, required this.hint});

  final String message;
  final String hint;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Container(
      padding: const EdgeInsets.all(22),
      decoration: BoxDecoration(
        color: AppTheme.seafoam.withValues(alpha: 0.08),
        borderRadius: BorderRadius.circular(24),
        border: Border.all(color: AppTheme.seafoam.withValues(alpha: 0.18)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: <Widget>[
          Text(message, style: theme.textTheme.titleLarge),
          const SizedBox(height: 8),
          Text(hint, style: theme.textTheme.bodyMedium),
        ],
      ),
    );
  }
}

class ComparisonInsightCard extends StatelessWidget {
  const ComparisonInsightCard({
    super.key,
    required this.title,
    required this.subtitle,
    required this.status,
    required this.matchType,
    required this.confidenceLabel,
    required this.confidenceScore,
    required this.relevanceScore,
    required this.rationale,
    required this.analystNote,
    required this.evidence,
  });

  final String title;
  final String subtitle;
  final String status;
  final String matchType;
  final String confidenceLabel;
  final double confidenceScore;
  final double relevanceScore;
  final List<String> rationale;
  final String analystNote;
  final List<EvidenceRecord> evidence;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Container(
      padding: const EdgeInsets.all(20),
      decoration: BoxDecoration(
        color: AppTheme.parchment,
        borderRadius: BorderRadius.circular(24),
        border: Border.all(color: AppTheme.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: <Widget>[
          Text(title, style: theme.textTheme.titleLarge),
          const SizedBox(height: 6),
          Text(subtitle, style: theme.textTheme.bodyMedium),
          const SizedBox(height: 14),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: <Widget>[
              StatusBadge(label: status),
              PillTag(
                label: matchType.replaceAll('_', ' '),
                color: AppTheme.seafoam,
              ),
              ConfidenceBadge(label: confidenceLabel, score: confidenceScore),
              PillTag(
                label: 'relevance ${relevanceScore.toStringAsFixed(2)}',
                color: AppTheme.amber,
              ),
            ],
          ),
          const SizedBox(height: 18),
          Text('Why it matched', style: theme.textTheme.titleMedium),
          const SizedBox(height: 10),
          BulletList(items: rationale),
          const SizedBox(height: 8),
          Text('Analyst note', style: theme.textTheme.titleMedium),
          const SizedBox(height: 8),
          Text(analystNote, style: theme.textTheme.bodyMedium),
          if (evidence.isNotEmpty) ...<Widget>[
            const SizedBox(height: 18),
            Text('Evidence retained', style: theme.textTheme.titleMedium),
            const SizedBox(height: 10),
            for (final item in evidence.take(3)) ...<Widget>[
              _EvidenceTile(evidence: item),
              const SizedBox(height: 10),
            ],
          ],
        ],
      ),
    );
  }
}

class _EvidenceTile extends StatelessWidget {
  const _EvidenceTile({required this.evidence});

  final EvidenceRecord evidence;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: AppTheme.paper.withValues(alpha: 0.88),
        borderRadius: BorderRadius.circular(18),
        border: Border.all(color: AppTheme.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: <Widget>[
          Text(
            evidence.claim,
            style: theme.textTheme.bodyMedium?.copyWith(color: AppTheme.ink),
          ),
          const SizedBox(height: 10),
          Wrap(
            spacing: 10,
            runSpacing: 8,
            children: <Widget>[
              PillTag(label: evidence.sourceScope, color: AppTheme.seafoam),
              PillTag(label: evidence.sourceType, color: AppTheme.amber),
              Text(evidence.sourceTitle, style: theme.textTheme.labelMedium),
            ],
          ),
        ],
      ),
    );
  }
}

class _GlowOrb extends StatelessWidget {
  const _GlowOrb({required this.diameter, required this.color});

  final double diameter;
  final Color color;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: diameter,
      height: diameter,
      decoration: BoxDecoration(
        shape: BoxShape.circle,
        gradient: RadialGradient(
          colors: <Color>[color, color.withValues(alpha: 0.0)],
        ),
      ),
    );
  }
}

List<Widget> _maybeChild(Widget? child) {
  if (child == null) {
    return const <Widget>[];
  }
  return <Widget>[child];
}

List<Widget> _maybeSubtitle(ThemeData theme, String? subtitle) {
  if (subtitle == null) {
    return const <Widget>[];
  }
  return <Widget>[
    const SizedBox(height: 6),
    Text(subtitle, style: theme.textTheme.bodyMedium),
  ];
}
