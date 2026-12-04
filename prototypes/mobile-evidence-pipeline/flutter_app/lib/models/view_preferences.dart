import 'dashboard_payload.dart';

enum ConfidencePreset { all, focused, strict }

class ViewPreferences {
  const ViewPreferences({
    this.confidencePreset = ConfidencePreset.all,
    this.includeReviewCandidates = true,
    this.showOnlyProductsWithMatches = true,
  });

  final ConfidencePreset confidencePreset;
  final bool includeReviewCandidates;
  final bool showOnlyProductsWithMatches;

  double get minConfidence {
    switch (confidencePreset) {
      case ConfidencePreset.all:
        return 0.0;
      case ConfidencePreset.focused:
        return 0.6;
      case ConfidencePreset.strict:
        return 0.8;
    }
  }

  String get confidenceLabel {
    switch (confidencePreset) {
      case ConfidencePreset.all:
        return 'All signals';
      case ConfidencePreset.focused:
        return '60%+ confidence';
      case ConfidencePreset.strict:
        return '80%+ confidence';
    }
  }

  String get reviewLabel => includeReviewCandidates
      ? 'Review candidates included'
      : 'Review candidates hidden';

  ViewPreferences copyWith({
    ConfidencePreset? confidencePreset,
    bool? includeReviewCandidates,
    bool? showOnlyProductsWithMatches,
  }) {
    return ViewPreferences(
      confidencePreset: confidencePreset ?? this.confidencePreset,
      includeReviewCandidates:
          includeReviewCandidates ?? this.includeReviewCandidates,
      showOnlyProductsWithMatches:
          showOnlyProductsWithMatches ?? this.showOnlyProductsWithMatches,
    );
  }

  bool includeProduct(ProductRecord product) {
    if (!showOnlyProductsWithMatches) {
      return true;
    }
    return product.topMatchCount > 0;
  }

  bool includeComparison(ComparisonCard comparison) {
    if (comparison.confidenceScore < minConfidence) {
      return false;
    }
    if (includeReviewCandidates) {
      return true;
    }
    return !comparison.status.toLowerCase().contains('review');
  }
}
