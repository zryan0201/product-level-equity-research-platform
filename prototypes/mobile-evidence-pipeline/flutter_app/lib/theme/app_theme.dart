import 'package:flutter/material.dart';

class AppTheme {
  static const Color paper = Color(0xFFF4F8FC);
  static const Color parchment = Color(0xFFFFFFFF);
  static const Color ink = Color(0xFF0E1726);
  static const Color slate = Color(0xFF6A778B);
  static const Color lagoon = Color(0xFF16C7C8);
  static const Color seafoam = Color(0xFF2F6BFF);
  static const Color amber = Color(0xFFF2B84B);
  static const Color terracotta = Color(0xFFF26D5B);
  static const Color border = Color(0xFFD7E2EE);

  static ThemeData light() {
    final colorScheme =
        ColorScheme.fromSeed(
          seedColor: lagoon,
          brightness: Brightness.light,
        ).copyWith(
          primary: lagoon,
          onPrimary: ink,
          secondary: amber,
          onSecondary: ink,
          tertiary: seafoam,
          onTertiary: parchment,
          surface: parchment,
          onSurface: ink,
          outline: border,
          error: terracotta,
          onError: parchment,
        );

    final base = ThemeData(useMaterial3: true, colorScheme: colorScheme);

    final textTheme = base.textTheme.copyWith(
      displayLarge: base.textTheme.displayLarge?.copyWith(
        color: ink,
        fontWeight: FontWeight.w700,
        letterSpacing: -1.4,
      ),
      displayMedium: base.textTheme.displayMedium?.copyWith(
        color: ink,
        fontWeight: FontWeight.w700,
        letterSpacing: -0.8,
      ),
      headlineLarge: base.textTheme.headlineLarge?.copyWith(
        color: ink,
        fontWeight: FontWeight.w700,
        letterSpacing: -0.5,
      ),
      headlineMedium: base.textTheme.headlineMedium?.copyWith(
        color: ink,
        fontWeight: FontWeight.w700,
      ),
      titleLarge: base.textTheme.titleLarge?.copyWith(
        color: ink,
        fontWeight: FontWeight.w700,
      ),
      titleMedium: base.textTheme.titleMedium?.copyWith(
        color: ink,
        fontWeight: FontWeight.w600,
      ),
      bodyLarge: base.textTheme.bodyLarge?.copyWith(color: ink, height: 1.55),
      bodyMedium: base.textTheme.bodyMedium?.copyWith(
        color: slate,
        height: 1.5,
      ),
      labelLarge: base.textTheme.labelLarge?.copyWith(
        color: ink,
        fontWeight: FontWeight.w600,
        letterSpacing: 1.1,
        fontFamily: 'Menlo',
      ),
      labelMedium: base.textTheme.labelMedium?.copyWith(
        color: slate,
        fontWeight: FontWeight.w600,
        letterSpacing: 0.8,
        fontFamily: 'Menlo',
      ),
    );

    return base.copyWith(
      scaffoldBackgroundColor: paper,
      textTheme: textTheme,
      dividerColor: border,
      cardTheme: CardThemeData(
        color: parchment,
        elevation: 0,
        margin: EdgeInsets.zero,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(28),
          side: const BorderSide(color: border),
        ),
      ),
      appBarTheme: const AppBarTheme(
        backgroundColor: Colors.transparent,
        foregroundColor: ink,
        elevation: 0,
      ),
      chipTheme: base.chipTheme.copyWith(
        backgroundColor: parchment,
        side: BorderSide(color: border),
        labelStyle: textTheme.labelMedium?.copyWith(color: ink),
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 3),
      ),
      navigationBarTheme: NavigationBarThemeData(
        backgroundColor: parchment.withValues(alpha: 0.94),
        indicatorColor: lagoon.withValues(alpha: 0.14),
        labelTextStyle: WidgetStatePropertyAll(
          textTheme.labelMedium?.copyWith(color: ink),
        ),
      ),
      filledButtonTheme: FilledButtonThemeData(
        style: FilledButton.styleFrom(
          backgroundColor: lagoon,
          foregroundColor: ink,
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(18),
          ),
          padding: const EdgeInsets.symmetric(horizontal: 18, vertical: 16),
        ),
      ),
      outlinedButtonTheme: OutlinedButtonThemeData(
        style: OutlinedButton.styleFrom(
          foregroundColor: ink,
          side: const BorderSide(color: border),
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(18),
          ),
          padding: const EdgeInsets.symmetric(horizontal: 18, vertical: 16),
        ),
      ),
    );
  }
}
