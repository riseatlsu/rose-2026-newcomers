#!/usr/bin/env python
# -*- coding: utf-8 -*-

__author__ = "Elijah Phifer"
__contact__ = "elijah.phifer@lsu.edu"

import os
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.ticker import MultipleLocator
from collections import defaultdict
from datetime import date as date_type, timedelta

class InflowVisualizer:
    def __init__(self, csv_path, output_folder='plots', filtered_repos_csv=None, plot_prefix='00_plot_inflow__00'):
        """
        Initialize the visualizer with inflow data.
        
        Args:
            csv_path: Path to the inflow.csv file
            output_folder: Folder to save the plots
            filtered_repos_csv: Path to filtered_repo_dataset.csv for distribution mapping
            plot_prefix: Prefix for plot filenames
        """
        self.csv_path = csv_path
        self.output_folder = output_folder
        self.filtered_repos_csv = filtered_repos_csv
        self.plot_prefix = plot_prefix
        
        # Create output folder if it doesn't exist
        if not os.path.exists(output_folder):
            os.makedirs(output_folder)
            print(f"Created output folder: {output_folder}")
        
        # Load the data
        print(f"Loading data from: {csv_path}")
        self.df = pd.read_csv(csv_path)
        
        # Extract week information and convert to proper format
        # ignore metadata columns that may appear in the CSV
        metadata_cols = {'project', 'owner_type', 'distribution_type'}
        self.week_columns = [col for col in self.df.columns if col not in metadata_cols]
        
        print(f"Loaded {len(self.df)} repositories with {len(self.week_columns)} weeks of data")
        
        # Convert week tuples to readable format
        self.week_labels = []
        for col in self.week_columns:
            # Column format is (week, year) as string
            week_str = col.strip('()').replace(' ', '')
            parts = week_str.split(',')
            if len(parts) == 2:
                week, year = int(parts[0]), int(parts[1])
                self.week_labels.append(f"{year}-W{week:02d}")
            else:
                self.week_labels.append(col)
        
        # Extract ROS distribution information
        print("Extracting ROS distribution information...")
        self.repo_distributions = self._extract_distributions()
        self._print_distribution_summary()
        
        # Create monthly aggregated data
        self.monthly_df = self._aggregate_to_monthly()
        self.month_columns = [col for col in self.monthly_df.columns if col != 'project']
        print(f"Aggregated to {len(self.month_columns)} months of data")

        # Load stratification variables (stars, forks, has_contributing, has_newcomer_labels)
        self.strat_df = self._load_stratification_data()
    
    def _extract_distributions(self):
        """
        Extract ROS distribution for each repository from filtered_repo_dataset.csv.
        Returns a dictionary mapping project names to distributions.
        """
        if not self.filtered_repos_csv or not os.path.exists(self.filtered_repos_csv):
            print(f"Warning: Filtered repos CSV not found: {self.filtered_repos_csv}")
            print("All repositories will be marked as 'unknown'")
            return {row['project']: 'unknown' for _, row in self.df.iterrows()}
        
        # Load the filtered repos dataset
        print(f"Loading distribution data from: {self.filtered_repos_csv}")
        filtered_df = pd.read_csv(self.filtered_repos_csv)
        
        # Filter to only include repositories in inflow.csv
        allowed_projects = set(self.df['project'].values)
        filtered_df['project_key'] = filtered_df['Owner'] + '/' + filtered_df['Name']
        filtered_df = filtered_df[filtered_df['project_key'].isin(allowed_projects)]
        print(f"  Filtered to {len(filtered_df)} repositories from inflow.csv")
        
        # Create a mapping using Owner/Name format to match inflow.csv project names
        distro_mapping = {}
        for _, row in filtered_df.iterrows():
            owner = row['Owner']
            name = row['Name']
            project_key = f"{owner}/{name}"
            distros = row.get('distros_present', '')
            
            # If multiple distributions, pick the most recent one for single-distro assignment
            if distros and '|' in distros:
                # For repos with multiple distros, pick the most recent one
                distro_list = distros.split('|')
                # Preference order: kilted > jazzy > humble > iron > rolling > galactic > foxy
                distro_priority = ['kilted', 'jazzy', 'humble', 'iron', 'rolling', 'galactic', 'foxy']
                assigned_distro = None
                for d in distro_priority:
                    if d in distro_list:
                        assigned_distro = d
                        break
                distro_mapping[project_key] = assigned_distro if assigned_distro else distro_list[0]
            elif distros:
                distro_mapping[project_key] = distros
            else:
                distro_mapping[project_key] = 'unknown'
        
        # Map each project in inflow.csv to its distribution
        repo_distros = {}
        unmapped_count = 0
        for _, row in self.df.iterrows():
            project = row['project']
            if project in distro_mapping:
                repo_distros[project] = distro_mapping[project]
            else:
                repo_distros[project] = 'unknown'
                unmapped_count += 1
                print(f"  Warning: Could not find distribution for: {project}")
        
        if unmapped_count > 0:
            print(f"  Total unmapped repositories: {unmapped_count}")
        
        return repo_distros
    
    def _extract_all_distributions(self):
        """
        Extract ALL ROS distributions for each repository (for multi-distro analysis).
        Returns a dictionary mapping project names to list of distributions.
        """
        if not self.filtered_repos_csv or not os.path.exists(self.filtered_repos_csv):
            print(f"Warning: Filtered repos CSV not found: {self.filtered_repos_csv}")
            return {row['project']: ['unknown'] for _, row in self.df.iterrows()}
        
        # Load the filtered repos dataset
        filtered_df = pd.read_csv(self.filtered_repos_csv)
        
        # Filter to only include repositories in inflow.csv
        allowed_projects = set(self.df['project'].values)
        filtered_df['project_key'] = filtered_df['Owner'] + '/' + filtered_df['Name']
        filtered_df = filtered_df[filtered_df['project_key'].isin(allowed_projects)]
        
        # Create a mapping using Owner/Name format to match inflow.csv project names
        distro_mapping = {}
        for _, row in filtered_df.iterrows():
            owner = row['Owner']
            name = row['Name']
            project_key = f"{owner}/{name}"
            distros = row.get('distros_present', '')
            
            if distros and '|' in distros:
                # Multiple distributions - return as list
                distro_mapping[project_key] = distros.split('|')
            elif distros:
                # Single distribution
                distro_mapping[project_key] = [distros]
            else:
                distro_mapping[project_key] = ['unknown']
        
        # Map each project in inflow.csv to its distributions
        repo_distros = {}
        for _, row in self.df.iterrows():
            project = row['project']
            if project in distro_mapping:
                repo_distros[project] = distro_mapping[project]
            else:
                repo_distros[project] = ['unknown']
        
        return repo_distros
    
    def _categorize_single_vs_multi_distro(self):
        """
        Categorize repositories as single-distro or multi-distro.
        Returns a dictionary mapping project names to category.
        """
        all_distros = self._extract_all_distributions()
        
        categorized = {}
        for project, distros in all_distros.items():
            if len(distros) == 1:
                categorized[project] = distros[0]
            else:
                categorized[project] = 'multi-distro'
        
        return categorized
    
    def _extract_owner_types(self):
        """
        Extract owner type (User/Organization) for each repository from filtered_repo_dataset.csv.
        Returns a dictionary mapping project names to owner types.
        """
        if not self.filtered_repos_csv or not os.path.exists(self.filtered_repos_csv):
            print(f"Warning: Filtered repos CSV not found: {self.filtered_repos_csv}")
            return {row['project']: 'unknown' for _, row in self.df.iterrows()}
        
        # Load the filtered repos dataset
        filtered_df = pd.read_csv(self.filtered_repos_csv)
        
        # Filter to only include repositories in inflow.csv
        allowed_projects = set(self.df['project'].values)
        filtered_df['project_key'] = filtered_df['Owner'] + '/' + filtered_df['Name']
        filtered_df = filtered_df[filtered_df['project_key'].isin(allowed_projects)]
        
        # Create a mapping using Owner/Name format to match inflow.csv project names
        owner_type_mapping = {}
        for _, row in filtered_df.iterrows():
            owner = row['Owner']
            name = row['Name']
            project_key = f"{owner}/{name}"
            owner_type = row.get('owner_type', 'unknown')
            
            # Normalize owner type
            if owner_type in ['User', 'Organization']:
                owner_type_mapping[project_key] = owner_type
            else:
                owner_type_mapping[project_key] = 'unknown'
        
        # Map each project in inflow.csv to its owner type
        repo_owner_types = {}
        unmapped_count = 0
        for _, row in self.df.iterrows():
            project = row['project']
            if project in owner_type_mapping:
                repo_owner_types[project] = owner_type_mapping[project]
            else:
                repo_owner_types[project] = 'unknown'
                unmapped_count += 1
        
        if unmapped_count > 0:
            print(f"  Could not find owner type for {unmapped_count} repositories")
        
        return repo_owner_types
    
    def _print_distribution_summary(self):
        """
        Print summary of distribution counts.
        """
        distro_counts = defaultdict(int)
        for distro in self.repo_distributions.values():
            distro_counts[distro] += 1
        
        print("\nDistribution Summary:")
        for distro in sorted(distro_counts.keys()):
            print(f"  {distro.capitalize():10} - {distro_counts[distro]:3d} repositories")
    
    def _iso_col_to_month_key(self, col):
        """Convert '(week, iso_year)' column name to 'YYYY-MM'.

        Uses the Thursday of each ISO week as the representative day for month
        assignment — mirroring how ISO week-year is formally defined (Thursday
        determines the year).

        Also handles a legacy naming bug in older inflow CSVs where late-December
        days (ISO week 1 of Y+1) were stored as column (1, Y) instead of (1, Y+1)
        because the export used calendar year instead of ISO year.  Detected by
        the presence of both (1, Y) and (1, Y+1) in the data.
        """
        week_str = col.strip('()').replace(' ', '')
        parts = week_str.split(',')
        if len(parts) != 2:
            return None
        week, col_year = int(parts[0]), int(parts[1])

        if week == 1:
            # If (1, Y) and (1, Y+1) both exist, (1, Y) is the legacy bug column
            # that really holds ISO week 1 of Y+1 (late-December days).
            next_col = f"(1, {col_year + 1})"
            iso_year = col_year + 1 if next_col in set(self.week_columns) else col_year
        else:
            iso_year = col_year

        try:
            monday = date_type.fromisocalendar(iso_year, week, 1)
            thursday = monday + timedelta(days=3)
            return f"{thursday.year}-{thursday.month:02d}"
        except ValueError:
            return None

    def _aggregate_to_monthly(self):
        """Aggregate weekly data to monthly using correct ISO date arithmetic."""
        print("Aggregating weekly data to monthly...")
        monthly_data = {'project': self.df['project'].values}
        month_groups = defaultdict(list)
        for col in self.week_columns:
            month_key = self._iso_col_to_month_key(col)
            if month_key:
                month_groups[month_key].append(col)
        for month_key in sorted(month_groups.keys()):
            monthly_data[month_key] = self.df[month_groups[month_key]].sum(axis=1).values
        return pd.DataFrame(monthly_data)

    def _month_tick_labels(self, month_keys):
        """Return (positions, labels) for a monthly x-axis numbered 0 to n."""
        n = len(month_keys)
        return list(range(n)), [str(i) for i in range(n)]
    
    def plot_aggregate_inflow(self, use_monthly=False):
        """
        Plot total inflow across all repositories.
        """
        period_type = "monthly" if use_monthly else "weekly"
        print(f"\nGenerating aggregate {period_type} inflow plot...")
        
        df_to_use = self.monthly_df if use_monthly else self.df
        period_columns = self.month_columns if use_monthly else self.week_columns
        
        # Calculate total inflow per period
        period_totals = df_to_use[period_columns].sum(axis=0)
        
        plt.figure(figsize=(7, 4.5))
        plt.plot(range(len(period_totals)), period_totals.values, linewidth=3, color='black')
        
        period_label = 'Month' if use_monthly else 'Week'
        plt.xlabel(period_label, fontsize=10)
        plt.ylabel('Total Newcomers Across All Repositories', fontsize=10)
        plt.grid(True, alpha=0.3)
        
        # Show period numbers on x-axis, from 0 (far right) to negative values (far left)
        num_periods = len(period_totals)
        step = max(1, num_periods // 5)
        tick_positions = list(range(0, num_periods, step))
        if tick_positions[-1] != num_periods - 1:
            tick_positions.append(num_periods - 1)
        tick_labels = [pos - (num_periods - 1) for pos in tick_positions]
        plt.xticks(tick_positions, tick_labels)
        
        # Add major and minor ticks for weeks
        ax = plt.gca()
        ax.xaxis.set_major_locator(MultipleLocator(step))
        ax.xaxis.set_minor_locator(MultipleLocator(1))
        
        plt.tight_layout()
        
        suffix = "monthly" if use_monthly else "weekly"
        output_path_png = os.path.join(self.output_folder, f'{self.plot_prefix}_aggregate_{suffix}.png')
        output_path_eps = os.path.join(self.output_folder, f'{self.plot_prefix}_aggregate_{suffix}.eps')
        plt.savefig(output_path_png, dpi=300, bbox_inches='tight')
        plt.savefig(output_path_eps, bbox_inches='tight')
        print(f"Saved: {output_path_png}")
        print(f"Saved: {output_path_eps}")
        
        plt.close()
    
    def plot_all_repositories(self, use_monthly=False):
        """
        Plot all repositories on the same chart.
        """
        period_type = "monthly" if use_monthly else "weekly"
        print(f"\nGenerating {period_type} plot with all {len(self.df)} repositories...")
        
        df_to_use = self.monthly_df if use_monthly else self.df
        period_columns = self.month_columns if use_monthly else self.week_columns
        
        plt.figure(figsize=(7, 5))
        
        # Plot each repository with very thin, semi-transparent lines
        for idx, (_, row) in enumerate(df_to_use.iterrows()):
            period_data = row[period_columns].values
            plt.plot(range(len(period_data)), period_data, 
                    linewidth=0.5, alpha=0.9, color='black')
        
        period_label = 'Month' if use_monthly else 'Week'
        plt.xlabel(period_label, fontsize=10)
        plt.ylabel('# Newcomers', fontsize=10)
        plt.grid(True, alpha=0.3)
        
        # Show period numbers on x-axis, from 0 (far right) to negative values (far left)
        num_periods = len(period_data)
        tick_positions = list(range(0, num_periods, 5))
        tick_labels = [pos - (num_periods - 1) for pos in tick_positions]
        plt.xticks(tick_positions, tick_labels)
        
        # Add major and minor ticks for weeks
        ax = plt.gca()
        ax.xaxis.set_major_locator(MultipleLocator(5))
        ax.xaxis.set_minor_locator(MultipleLocator(1))
        
        plt.tight_layout()
        
        suffix = "monthly" if use_monthly else "weekly"
        output_path_png = os.path.join(self.output_folder, f'{self.plot_prefix}_all_repositories_{suffix}.png')
        output_path_eps = os.path.join(self.output_folder, f'{self.plot_prefix}_all_repositories_{suffix}.eps')
        plt.savefig(output_path_png, dpi=300, bbox_inches='tight')
        plt.savefig(output_path_eps, bbox_inches='tight')
        print(f"Saved: {output_path_png}")
        print(f"Saved: {output_path_eps}")
        
        plt.close()
    
    
    def plot_distribution_inflow_multi_category(self, use_monthly=False):
        """
        Plot aggregate inflow by ROS distribution.
        There is a 'multi-distro' category for repos supporting multiple distributions.
        """
        period_type = "monthly" if use_monthly else "weekly"
        print(f"\nGenerating distribution-based {period_type} inflow plot (multi-distro as separate category)...")
        
        df_to_use = self.monthly_df if use_monthly else self.df
        period_columns = self.month_columns if use_monthly else self.week_columns
        
        # Get categorization (single distro name or 'multi-distro')
        repo_categories = self._categorize_single_vs_multi_distro()
        
        # Group repositories by category
        category_data = defaultdict(lambda: [0] * len(period_columns))
        category_repo_counts = defaultdict(int)
        
        for _, row in df_to_use.iterrows():
            project = row['project']
            category = repo_categories.get(project, 'unknown')
            period_data = pd.to_numeric(row[period_columns], errors='coerce').values
            
            category_repo_counts[category] += 1
            for i, value in enumerate(period_data):
                if pd.notna(value):
                    category_data[category][i] += value
        
        # Print repo counts per category
        print("\nRepository counts per category:")
        for category in sorted(category_repo_counts.keys()):
            print(f"  {category.capitalize():15} - {category_repo_counts[category]:3d} repositories")
        
        # Define colors and line styles for each category
        category_colors = {
            'foxy': '#FF6B6B',
            'galactic': '#4ECDC4',
            'humble': '#1F618D',  # Darker blue for better colorblind accessibility
            'iron': '#96CEB4',
            'jazzy': '#A9B83E',  # More green (less yellow) for better colorblind accessibility
            'kilted': '#9B59B6',
            'rolling': '#BC6C25',
            'multi-distro': '#E74C3C',
            'unknown': '#95A5A6'
        }
        
        category_linestyles = {
            'foxy': '-',
            'galactic': ':',
            'humble': '-.',
            'iron': (0, (3, 1, 1, 1)),  # dash-dot-dot pattern
            'jazzy': '--',
            'kilted': (0, (5, 2)),  # custom dash pattern
            'rolling': (0, (3, 5, 1, 5)),  # dash-dot pattern with spacing
            'multi-distro': '-',  # solid line
            'unknown': (0, (1, 1))  # densely dotted
        }
        
        # Create the plot (sized for single column)
        plt.figure(figsize=(3.5, 2.5))
        
        # Plot multi-distro first so it's in the background
        plot_order = ['multi-distro'] + [c for c in sorted(category_data.keys()) if c not in ['multi-distro', 'unknown']] + ['unknown']
        
        for category in plot_order:
            if category not in category_data:
                continue
            
            weekly_totals = category_data[category]
            color = category_colors.get(category, '#000000')
            linestyle = category_linestyles.get(category, '-')
            
            if category == 'multi-distro':
                label = f"Multi-Distribution (n={category_repo_counts[category]})"
                linewidth = 2
            elif category == 'unknown':
                label = f"Unknown/Other (n={category_repo_counts[category]})"
                linewidth = 1.5
            else:
                label = f"{category.capitalize()} only (n={category_repo_counts[category]})"
                linewidth = 1.5
            
            period_totals = category_data[category]
            plt.plot(range(len(period_totals)), period_totals, 
                    linewidth=linewidth, alpha=0.8, color=color, label=label, linestyle=linestyle)
        
        plt.xlabel('Month' if use_monthly else 'Week', fontsize=12)
        plt.ylabel('# Newcomers', fontsize=12)
        plt.legend(loc='upper left', ncol=1,
                   fontsize=8, framealpha=0, handlelength=1,
                   handletextpad=0.2, borderpad=0)
        plt.grid(True, color='#d9d9d9', linewidth=0.5)

        ax = plt.gca()
        if use_monthly:
            tick_positions, tick_labels = self._month_tick_labels(period_columns)
            plt.xticks(tick_positions, tick_labels, rotation=0, fontsize=8)
            ax.xaxis.set_major_locator(MultipleLocator(1))
        else:
            num_periods = len(period_totals)
            tick_step = 3
            tick_positions = list(range(num_periods - 1, -1, -tick_step))[::-1]
            tick_labels = [pos - (num_periods - 1) for pos in tick_positions]
            plt.xticks(tick_positions, tick_labels, rotation=0, fontsize=9)
            ax.xaxis.set_major_locator(MultipleLocator(tick_step))
            ax.xaxis.set_minor_locator(MultipleLocator(1))
        plt.yticks(fontsize=9)

        plt.tight_layout()

        output_path_png = os.path.join(self.output_folder, 'newcomer_inflow_distribution.png')
        output_path_eps = os.path.join(self.output_folder, 'newcomer_inflow_distribution.eps')
        plt.savefig(output_path_png, dpi=300, bbox_inches='tight')
        plt.savefig(output_path_eps, bbox_inches='tight')
        print(f"Saved: {output_path_png}")
        print(f"Saved: {output_path_eps}")
        
        plt.close()
    
    def plot_owner_type_inflow(self, use_monthly=False):
        """
        Plot aggregate inflow by owner type (User vs Organization).
        """
        period_type = "monthly" if use_monthly else "weekly"
        print(f"\nGenerating owner type {period_type} inflow plot...")
        
        df_to_use = self.monthly_df if use_monthly else self.df
        period_columns = self.month_columns if use_monthly else self.week_columns
        
        # Get owner types for each repo
        repo_owner_types = self._extract_owner_types()
        
        # Group repositories by owner type
        owner_type_data = defaultdict(lambda: [0] * len(period_columns))
        owner_type_repo_counts = defaultdict(int)
        
        for _, row in df_to_use.iterrows():
            project = row['project']
            owner_type = repo_owner_types.get(project, 'unknown')
            period_data = pd.to_numeric(row[period_columns], errors='coerce').values
            
            owner_type_repo_counts[owner_type] += 1
            for i, value in enumerate(period_data):
                if pd.notna(value):
                    owner_type_data[owner_type][i] += value
        
        # Print repo counts per owner type
        print("\nRepository counts per owner type:")
        for owner_type in sorted(owner_type_repo_counts.keys()):
            print(f"  {owner_type:15} - {owner_type_repo_counts[owner_type]:3d} repositories")
        
        # Define colors and line styles for each owner type
        owner_type_colors = {
            'Organization': '#3498DB',  # Blue
            'User': '#E67E22',          # Orange
            'unknown': '#95A5A6'        # Gray
        }
        
        owner_type_linestyles = {
            'Organization': '-',
            'User': '--',
            'unknown': ':'
        }
        
        # Create the plot (sized for single column)
        plt.figure(figsize=(3.5, 2.5))
        
        # Plot each owner type
        plot_order = ['Organization', 'User', 'unknown']
        for owner_type in plot_order:
            if owner_type not in owner_type_data:
                continue
            
            period_totals = owner_type_data[owner_type]
            color = owner_type_colors.get(owner_type, '#000000')
            linestyle = owner_type_linestyles.get(owner_type, '-')
            label = f"{owner_type} (n={owner_type_repo_counts[owner_type]})"
            
            if owner_type == 'Organization':
                linewidth = 2
            else:
                linewidth = 1.5
            
            plt.plot(range(len(period_totals)), period_totals, 
                    linewidth=linewidth, alpha=0.8, color=color, label=label, linestyle=linestyle)
        
        plt.xlabel('Month' if use_monthly else 'Week', fontsize=12)
        plt.ylabel('# Newcomers', fontsize=12)
        plt.legend(loc='upper left', ncol=1,
                   fontsize=8, framealpha=0, handlelength=1,
                   handletextpad=0.2, borderpad=0)
        plt.grid(True, color='#d9d9d9', linewidth=0.5)

        ax = plt.gca()
        if use_monthly:
            tick_positions, tick_labels = self._month_tick_labels(period_columns)
            plt.xticks(tick_positions, tick_labels, rotation=0, fontsize=8)
            ax.xaxis.set_major_locator(MultipleLocator(1))
        else:
            num_periods = len(period_totals)
            tick_step = 3
            tick_positions = list(range(num_periods - 1, -1, -tick_step))[::-1]
            tick_labels = [pos - (num_periods - 1) for pos in tick_positions]
            plt.xticks(tick_positions, tick_labels, rotation=0, fontsize=9)
            ax.xaxis.set_major_locator(MultipleLocator(tick_step))
            ax.xaxis.set_minor_locator(MultipleLocator(1))
        plt.yticks(fontsize=9)

        plt.tight_layout()

        output_path_png = os.path.join(self.output_folder, 'newcomer_inflow_owner.png')
        output_path_eps = os.path.join(self.output_folder, 'newcomer_inflow_owner.eps')
        plt.savefig(output_path_png, dpi=300, bbox_inches='tight')
        plt.savefig(output_path_eps, bbox_inches='tight')
        print(f"Saved: {output_path_png}")
        print(f"Saved: {output_path_eps}")
        
        plt.close()
    
    # ------------------------------------------------------------------ #
    #  Stratification helpers                                             #
    # ------------------------------------------------------------------ #

    def _load_stratification_data(self):
        """Load per-repo stratification columns from filtered_repo_dataset.csv."""
        if not self.filtered_repos_csv or not os.path.exists(self.filtered_repos_csv):
            print("Warning: filtered_repos_csv not available for stratification.")
            return None
        df = pd.read_csv(self.filtered_repos_csv)
        df['project_key'] = df['Owner'] + '/' + df['Name']
        allowed = set(self.df['project'].values)
        df = df[df['project_key'].isin(allowed)]
        return df.set_index('project_key')

    def _median_split(self, col):
        """Return (strat_dict, median) splitting repos above/below median of col."""
        if self.strat_df is None:
            return {}, 0
        values = pd.to_numeric(self.strat_df[col], errors='coerce').dropna()
        median = values.median()
        high = f'Above median ({median:.0f})'
        low  = f'At/below median ({median:.0f})'
        strat = {}
        for project, row in self.strat_df.iterrows():
            val = pd.to_numeric(row.get(col), errors='coerce')
            if pd.isna(val):
                continue
            strat[project] = high if val > median else low
        return strat, median

    def _iqr_split(self, col):
        """Return strat_dict splitting repos into three tiers by IQR of col.

        Tier 1: value < Q1  (below interquartile range)
        Tier 2: Q1 <= value <= Q3  (within interquartile range)
        Tier 3: value > Q3  (above interquartile range)
        """
        if self.strat_df is None:
            return {}, 0, 0
        values = pd.to_numeric(self.strat_df[col], errors='coerce').dropna()
        q1 = values.quantile(0.25)
        q3 = values.quantile(0.75)
        tier1 = f'Tier 1: < {q1:.0f}'
        tier2 = f'Tier 2: {q1:.0f}–{q3:.0f}'
        tier3 = f'Tier 3: > {q3:.0f}'
        strat = {}
        for project, row in self.strat_df.iterrows():
            val = pd.to_numeric(row.get(col), errors='coerce')
            if pd.isna(val):
                continue
            if val < q1:
                strat[project] = tier1
            elif val <= q3:
                strat[project] = tier2
            else:
                strat[project] = tier3
        return strat, q1, q3

    def _boolean_split(self, col, true_label, false_label):
        """Return strat_dict splitting repos by a boolean column."""
        if self.strat_df is None:
            return {}
        strat = {}
        for project, row in self.strat_df.iterrows():
            val = row.get(col, False)
            if isinstance(val, str):
                val = val.strip().lower() in ('true', '1', 'yes')
            strat[project] = true_label if bool(val) else false_label
        return strat

    def _plot_stratified(self, strat_dict, filename_base, group_colors, group_linestyles=None):
        """Generic two-group monthly inflow plot saved to figs/stratified/."""
        period_columns = self.month_columns
        df_to_use = self.monthly_df

        group_data   = defaultdict(lambda: [0] * len(period_columns))
        group_counts = defaultdict(int)

        for _, row in df_to_use.iterrows():
            project = row['project']
            group = strat_dict.get(project)
            if group is None:
                continue
            vals = pd.to_numeric(row[period_columns], errors='coerce').values
            group_counts[group] += 1
            for i, v in enumerate(vals):
                if pd.notna(v):
                    group_data[group][i] += v

        plt.figure(figsize=(3.5, 2.5))
        for group, color in group_colors.items():
            if group not in group_data:
                continue
            ls  = (group_linestyles or {}).get(group, '-')
            lw  = 2 if list(group_colors.keys()).index(group) == 0 else 1.5
            plt.plot(range(len(group_data[group])), group_data[group],
                     linewidth=lw, alpha=0.8, color=color,
                     label=f"{group} (n={group_counts[group]})", linestyle=ls)

        plt.xlabel('Month', fontsize=12)
        plt.ylabel('# Newcomers', fontsize=12)
        plt.legend(loc='upper left', ncol=1, fontsize=8, framealpha=0,
                   handlelength=1, handletextpad=0.2, borderpad=0)
        plt.grid(True, color='#d9d9d9', linewidth=0.5)

        ax = plt.gca()
        tick_positions, tick_labels = self._month_tick_labels(period_columns)
        plt.xticks(tick_positions, tick_labels, rotation=0, fontsize=8)
        ax.xaxis.set_major_locator(MultipleLocator(1))
        plt.yticks(fontsize=9)
        plt.tight_layout()

        out_dir = os.path.join(self.output_folder, 'stratified')
        os.makedirs(out_dir, exist_ok=True)
        plt.savefig(os.path.join(out_dir, f'{filename_base}.png'), dpi=300, bbox_inches='tight')
        plt.savefig(os.path.join(out_dir, f'{filename_base}.eps'), bbox_inches='tight')
        print(f"Saved: {out_dir}/{filename_base}.png/eps")
        plt.close()

    # ------------------------------------------------------------------ #
    #  Stratified plots                                                    #
    # ------------------------------------------------------------------ #

    def plot_stars_stratified(self):
        strat, median = self._median_split('Number of stars')
        high = f'Above median ({median:.0f})'
        low  = f'At/below median ({median:.0f})'
        self._plot_stratified(strat, 'stratified_stars',
                              {high: '#3498DB', low: '#E67E22'},
                              {high: '-',       low: '--'})

    def plot_stars_tiered(self):
        strat, q1, q3 = self._iqr_split('Number of stars')
        tier1 = f'Tier 1: < {q1:.0f}'
        tier2 = f'Tier 2: {q1:.0f}–{q3:.0f}'
        tier3 = f'Tier 3: > {q3:.0f}'
        self._plot_stratified(strat, 'stratified_stars_tiered',
                              {tier1: '#E74C3C', tier2: '#9B59B6', tier3: '#27AE60'},
                              {tier1: '--',      tier2: ':',       tier3: '-'})

    def plot_integrators_tiered(self):
        strat, q1, q3 = self._iqr_split('integrators_count')
        tier1 = f'Tier 1: < {q1:.0f}'
        tier2 = f'Tier 2: {q1:.0f}–{q3:.0f}'
        tier3 = f'Tier 3: > {q3:.0f}'
        self._plot_stratified(strat, 'stratified_integrators_tiered',
                              {tier1: '#E74C3C', tier2: '#9B59B6', tier3: '#27AE60'},
                              {tier1: '--',      tier2: ':',       tier3: '-'})

    def plot_time_to_merge_tiered(self):
        strat, q1, q3 = self._iqr_split('Average time to merge a pull request (days)')
        tier1 = f'Tier 1: < {q1:.0f}'
        tier2 = f'Tier 2: {q1:.0f}–{q3:.0f}'
        tier3 = f'Tier 3: > {q3:.0f}'
        self._plot_stratified(strat, 'stratified_time_to_merge_tiered',
                              {tier1: '#E74C3C', tier2: '#9B59B6', tier3: '#27AE60'},
                              {tier1: '--',      tier2: ':',       tier3: '-'})

    def plot_forks_stratified(self):
        strat, median = self._median_split('Number of forks')
        high = f'Above median ({median:.0f})'
        low  = f'At/below median ({median:.0f})'
        self._plot_stratified(strat, 'stratified_forks',
                              {high: '#3498DB', low: '#E67E22'},
                              {high: '-',       low: '--'})

    def plot_contributing_stratified(self):
        strat = self._boolean_split('has_contributing',
                                    'Has CONTRIBUTING', 'No CONTRIBUTING')
        self._plot_stratified(strat, 'stratified_contributing',
                              {'Has CONTRIBUTING': '#3498DB', 'No CONTRIBUTING': '#E67E22'},
                              {'Has CONTRIBUTING': '-',       'No CONTRIBUTING': '--'})

    def plot_newcomer_labels_stratified(self):
        strat = self._boolean_split('has_newcomer_labels',
                                    'Has newcomer labels', 'No newcomer labels')
        self._plot_stratified(strat, 'stratified_newcomer_labels',
                              {'Has newcomer labels': '#3498DB', 'No newcomer labels': '#E67E22'},
                              {'Has newcomer labels': '-',       'No newcomer labels': '--'})

    def plot_cumulative_inflow(self, use_monthly=True):
        """Plot cumulative newcomer inflow summed across all repositories."""
        period_type = "monthly" if use_monthly else "weekly"
        print(f"\nGenerating cumulative {period_type} inflow plot...")

        df_to_use     = self.monthly_df     if use_monthly else self.df
        period_columns = self.month_columns if use_monthly else self.week_columns

        period_totals = df_to_use[period_columns].apply(
            pd.to_numeric, errors='coerce'
        ).sum(axis=0).values

        plt.figure(figsize=(3.5, 2.5))
        plt.plot(range(len(period_totals)), period_totals,
                 linewidth=2, color='#1F618D')

        plt.xlabel('Month' if use_monthly else 'Week', fontsize=12)
        plt.ylabel('# Newcomers', fontsize=12)
        plt.grid(True, color='#d9d9d9', linewidth=0.5)

        ax = plt.gca()
        if use_monthly:
            tick_positions, tick_labels = self._month_tick_labels(period_columns)
            plt.xticks(tick_positions, tick_labels, rotation=0, fontsize=8)
            ax.xaxis.set_major_locator(MultipleLocator(1))
        else:
            num_periods = len(period_totals)
            tick_step   = 3
            tick_positions = list(range(num_periods - 1, -1, -tick_step))[::-1]
            tick_labels    = [pos - (num_periods - 1) for pos in tick_positions]
            plt.xticks(tick_positions, tick_labels, rotation=0, fontsize=9)
            ax.xaxis.set_major_locator(MultipleLocator(tick_step))
            ax.xaxis.set_minor_locator(MultipleLocator(1))
        plt.yticks(fontsize=9)

        plt.tight_layout()

        suffix = "monthly" if use_monthly else "weekly"
        out_png = os.path.join(self.output_folder, f'newcomer_inflow_cumulative_{suffix}.png')
        out_eps = os.path.join(self.output_folder, f'newcomer_inflow_cumulative_{suffix}.eps')
        plt.savefig(out_png, dpi=300, bbox_inches='tight')
        plt.savefig(out_eps, bbox_inches='tight')
        print(f"Saved: {out_png}")
        print(f"Saved: {out_eps}")
        plt.close()

    def generate_plot(self):
        """
        Generate the visualizations (both weekly and monthly versions).
        """
        print("\n" + "="*60)
        print("GENERATING NEWCOMER INFLOW VISUALIZATIONS")
        print("="*60)

        self.plot_cumulative_inflow(use_monthly=True)
        self.plot_distribution_inflow_multi_category(use_monthly=True)
        self.plot_owner_type_inflow(use_monthly=True)
        self.plot_stars_stratified()
        self.plot_stars_tiered()
        self.plot_integrators_tiered()
        self.plot_time_to_merge_tiered()
        self.plot_forks_stratified()
        self.plot_contributing_stratified()
        self.plot_newcomer_labels_stratified()

        print("\n" + "="*60)
        print(f"Plots saved to: {os.path.abspath(self.output_folder)}")
        print("="*60)

if __name__ == '__main__':
    # Use paths relative to script location
    script_dir = os.path.dirname(os.path.abspath(__file__))
    csv_path = os.path.join(script_dir, 'tables', 'inflow.csv')
    output_folder = os.path.join(script_dir, '..', 'figs')
    filtered_repos_csv = os.path.join(script_dir, '..', 'out', 'filtered_repo_dataset.csv')
    
    # Check if CSV exists
    if not os.path.exists(csv_path):
        print(f"ERROR: Could not find inflow.csv at: {csv_path}")
        print("Please run 00_inflow.py first to generate the data.")
    else:
        visualizer = InflowVisualizer(csv_path, output_folder, filtered_repos_csv)
        visualizer.generate_plot()
