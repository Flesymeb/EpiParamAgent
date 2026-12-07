"""Second batch: 3,720 movies overall; 3,719 with observed genres. Adjusted budget, genre and release-month associations.

Run: python multivariable_regression.py
Dependencies: numpy pandas openpyxl scipy statsmodels matplotlib
Writes only 04_budget_models.png, 05_genre_month_effects.png and 06_model_checks.png.
The first batch is preserved. Detailed numerical results are printed, not saved.
"""
from pathlib import Path
import argparse
import ast
import hashlib
import json
import re

import numpy as np
import pandas as pd
from scipy import stats
import statsmodels.api as sm
from statsmodels.nonparametric.smoothers_lowess import lowess
from statsmodels.stats.diagnostic import het_breuschpagan
from statsmodels.stats.multitest import multipletests
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import MaxNLocator

EXPECTED_IDS = "33486fde8b744686d844cd200c8e43b0cef8fe5e4c7ae76ec79f2f79f789c860"
FORMS = ["Linear-Linear", "Log-Log"]
COLORS = ["#4C72B0", "#DD8452"]
RED = "#C44E52"


def parse_list(value):
    if isinstance(value, list): return value
    if pd.isna(value): return []
    try: result = json.loads(value)
    except (ValueError, TypeError): result = ast.literal_eval(value)
    if not isinstance(result, list): raise ValueError("Invalid list field")
    return result


def prepare(path):
    # Agreed sample: the original 3,719 IDs plus 48382; 50875 is not included.
    # Accept the supplied 3,721-row CSV or the exact agreed 3,720-row subset.
    d = pd.read_csv(path) if path.suffix.lower() == ".csv" else pd.read_excel(path, engine="openpyxl")
    if not d.id.is_unique or d.id.isna().any():
        raise ValueError("Movie IDs must be present and unique.")
    full_hash = hashlib.sha256(json.dumps(sorted(d.id.astype(int).tolist())).encode()).hexdigest()
    if len(d) == 3721 and full_hash == "be65e5357fbf869fcc75facbf25abc9e94bfd3ecb3f22c6c71969d63f4ba35e5":
        d = d.loc[d.id.ne(50875)].copy()
    ids_hash = hashlib.sha256(json.dumps(sorted(d.id.astype(int).tolist())).encode()).hexdigest()
    if len(d) != 3720 or ids_hash != EXPECTED_IDS:
        raise ValueError("Use the agreed 3,720 IDs or the supplied 3,721-row source CSV.")
    # Stable ordering makes seeded cross-validation reproducible across file orders.
    d = d.sort_values("id").reset_index(drop=True)
    if not (d.budget.gt(0).all() and d.revenue.gt(0).all()):
        raise ValueError("Budget and revenue must be present and positive; no rows are silently dropped.")
    d = d.assign(B=d.budget/1e6, R=d.revenue/1e6)
    dates = pd.to_datetime(d.release_date, format="mixed", errors="raise")
    if dates.isna().any() or d.original_language.isna().any():
        raise ValueError("Missing release date or language requires an explicit treatment decision.")
    d["year"] = dates.dt.year; d["month"] = dates.dt.month
    d["era"] = np.where(d.year<1980,"Pre-1980",(d.year//10*10).astype(str)+"s")
    genres = d.genres.map(parse_list).map(lambda xs:[g["name"] for g in xs])
    d["genre_observed"] = genres.map(bool)
    if set(d.loc[~d.genre_observed, "id"]) != {48382}:
        raise ValueError("Unexpected missing genres: review the sample before fitting.")
    countries = d.production_countries.map(parse_list)
    groups = countries.map(lambda xs:"Unknown" if not xs else ("US" if any(x.get("iso_3166_1")=="US" for x in xs) else "Non-US"))
    counts = pd.Series([g for xs in genres.loc[d.genre_observed] for g in set(xs)]).value_counts()
    genre_names = sorted(counts[counts>=30].index)
    # Rare labels are not estimated separately; their movies remain in every model.
    controls = pd.DataFrame({"English":d.original_language.eq("en").astype(float)},index=d.index)
    eras = pd.Series(pd.Categorical(d.era,categories=["Pre-1980","1980s","1990s","2000s","2010s","2020s"]),index=d.index)
    countries_cat = pd.Series(pd.Categorical(groups,categories=["US","Non-US","Unknown"]),index=d.index)
    controls = pd.concat([controls,pd.get_dummies(eras,prefix="era",drop_first=True,dtype=float),
                          pd.get_dummies(countries_cat,prefix="country",drop_first=True,dtype=float)],axis=1)
    genre_x = pd.DataFrame({"genre_"+g:genres.map(lambda xs:float(g in xs)) for g in genre_names},index=d.index)
    month = pd.Series(pd.Categorical(d.month,categories=range(1,13)),index=d.index)
    month_x = pd.get_dummies(month,prefix="month",drop_first=True,dtype=float)
    designs = {}
    for form in FORMS:
        b = d.B if form=="Linear-Linear" else np.log(d.B)
        x0 = pd.DataFrame({"const":1.,"budget":b},index=d.index)
        x1 = pd.concat([x0,controls],axis=1)
        # The user explicitly approved complete-genre cases for genre models only.
        # Empty genres are unknown, never treated as confirmed absence of all labels.
        x2 = pd.concat([x1,genre_x],axis=1).loc[d.genre_observed].copy()
        x3 = pd.concat([x2,month_x.loc[x2.index]],axis=1)
        designs[form] = {"M0":x0,"M1":x1,"M2":x2,"M3":x3}
    return d,designs,counts,genre_names,counts[counts<30].to_dict()


def response(d,form):
    return d.R if form=="Linear-Linear" else np.log(d.R)


def fit(y,x):
    if np.linalg.matrix_rank(x.to_numpy())!=x.shape[1]: raise ValueError("Design matrix is not full rank")
    result = sm.OLS(y,x).fit(cov_type="HC3",use_t=True)
    if not np.isfinite(np.asarray(result.cov_params())).all(): raise ValueError("Non-finite HC3 covariance")
    return result


def fit_models(d,designs):
    return {form:{step:fit(response(d.loc[x.index],form),x) for step,x in xs.items()} for form,xs in designs.items()}


def quadratic(x,form):
    result = x.copy()
    # Fixed pivot = full-sample median budget, 28 million, for interpretable scaling.
    result["budget_squared"] = ((x.budget-28)/100)**2 if form=="Linear-Linear" else (x.budget-np.log(28))**2
    return result


def cv_metrics(d,x,form):
    d = d.loc[x.index]
    folds = np.array_split(np.random.default_rng(218).permutation(len(d)),5)
    prediction = np.full(len(d),np.nan)
    y = response(d,form)
    for test in folds:
        train = np.setdiff1d(np.arange(len(d)),test)
        m = fit(y.iloc[train],x.iloc[train])
        p = np.asarray(m.predict(x.iloc[test]))
        if form=="Log-Log": p = np.exp(p)*np.mean(np.exp(m.resid))
        prediction[test] = p
    assert np.isfinite(prediction).all()
    error = prediction-d.R.to_numpy()
    return {"MAE":float(np.mean(np.abs(error))),"RMSE":float(np.sqrt(np.mean(error**2))),
            "negative_pct":float(np.mean(prediction<0)*100)}


def joint_test(model,terms):
    r = np.zeros((len(terms),len(model.params)))
    for i,term in enumerate(terms): r[i,list(model.params.index).index(term)]=1
    test = model.wald_test(r,use_f=True,scalar=True)
    return float(test.pvalue)


def effect_table(model,terms):
    ci = model.conf_int().loc[terms]
    table = pd.DataFrame({"term":terms,"beta":model.params.loc[terms].values,
                          "lo":ci.iloc[:,0].values,"hi":ci.iloc[:,1].values,
                          "p":model.pvalues.loc[terms].values})
    table["pct"] = 100*np.expm1(table.beta)
    table["pct_lo"] = 100*np.expm1(table.lo)
    table["pct_hi"] = 100*np.expm1(table.hi)
    table["p_BH"] = multipletests(table.p,method="fdr_bh")[1]
    return table


def numerical_analysis(d,designs,models):
    # Every CV competitor is evaluated on the SAME 3,719 genre-complete movies.
    # M0/M1 coefficients above still use all 3,720 movies as agreed.
    complete = d.loc[designs[FORMS[0]]["M3"].index]
    metrics = {form:cv_metrics(complete,designs[form]["M3"],form) for form in FORMS}
    masks = [pd.Series(True,index=complete.index),complete.revenue.ge(50000),complete.revenue.ge(100000)]
    sensitivity = {form:[fit(response(complete.loc[mask],form),designs[form]["M3"].loc[mask]) for mask in masks] for form in FORMS}
    extended = {}
    for form in FORMS:
        xq = quadratic(designs[form]["M3"],form)
        mq = fit(response(complete,form),xq)
        extended[form] = {"p_quadratic":float(mq.pvalues["budget_squared"]),"CV":cv_metrics(complete,xq,form),
                          "M0_CV":cv_metrics(complete,designs[form]["M0"].loc[complete.index],form),
                          "CV_n":len(complete)}
    return metrics,sensitivity,extended


def style():
    plt.rcParams.update({
        "font.family":"DejaVu Sans","font.size":10,"axes.titlesize":11,"axes.labelsize":9.5,
        "xtick.labelsize":8.5,"ytick.labelsize":8.5,"axes.facecolor":"#EDEFF5",
        "figure.facecolor":"white","savefig.facecolor":"white","axes.edgecolor":"white",
        "axes.grid":True,"grid.color":"white","grid.linewidth":.8,"axes.axisbelow":True,
        "axes.spines.top":False,"axes.spines.right":False,"axes.spines.left":False,
        "axes.spines.bottom":False,"xtick.major.size":0,"ytick.major.size":0,
        "text.color":"#283443","axes.labelcolor":"#364251",
        "xtick.color":"#526070","ytick.color":"#526070","mathtext.fontset":"dejavusans"})


def header(fig,title,subtitle):
    fig.text(.075,.973,title,fontsize=14,weight="bold",va="top")
    fig.text(.075,.930,subtitle,fontsize=9,color="#647080",va="top")


def save(fig,out,name):
    for artist in fig.findobj():
        if hasattr(artist,"get_text") and re.search(r"[\u4e00-\u9fff]",str(artist.get_text())):
            raise ValueError("Non-English figure text detected")
    fig.savefig(out/name,dpi=300)
    plt.close(fig)


def plot_budget(d,designs,models,metrics,extended,out):
    fig,axs=plt.subplots(2,2,figsize=(11,7.8))
    fig.subplots_adjust(left=.075,right=.985,bottom=.15,top=.855,hspace=.57,wspace=.28)
    header(fig,"Budget remains positively associated with revenue",
           "M0: budget  |  M1: + era, language, country  |  M2: + genres  |  M3: + release month")
    for j,form in enumerate(FORMS):
        steps=list(models[form]);fits=list(models[form].values())
        beta=np.array([m.params['budget'] for m in fits])
        ci=np.array([m.conf_int().loc['budget'] for m in fits])
        ax=axs[0,j]
        ax.fill_between(range(4),ci[:,0],ci[:,1],color=COLORS[j],alpha=.17,linewidth=0)
        ax.plot(range(4),beta,color=COLORS[j],marker='o',lw=1.8,ms=5)
        ax.set_xticks(range(4),[f"{step}\nn={int(m.nobs):,}" for step,m in zip(steps,fits)])
        ax.set_title(f"{'ab'[j]}  {form}: budget coefficient",loc='left',weight='bold',pad=10)
        ax.set_ylabel("Revenue / budget slope" if j==0 else "Budget elasticity")
        ax.set_xlim(-.12,3.12)
        # Include zero so coefficient changes do not visually exaggerate the effect.
        ax.set_ylim(0,max(ci[:,1])*1.12)
        ax.yaxis.set_major_locator(MaxNLocator(4))
        ax.text(.03,.07,f"Adjusted R²: {fits[0].rsquared_adj:.3f} to {fits[-1].rsquared_adj:.3f}",
                transform=ax.transAxes,fontsize=8.3,color='#526070')

    # Standardize over the observed covariates and express each form relative to
    # its own 28M budget reference; log-log is a geometric-level ratio.
    ax=axs[1,0]
    complete = d.loc[designs[FORMS[0]]["M3"].index]
    grid=np.linspace(float(complete.B.quantile(.05)),float(complete.B.quantile(.95)),160)
    for j,form in enumerate(FORMS):
        model=models[form]['M3'];cov=np.asarray(model.cov_params());beta=np.asarray(model.params)
        xref=designs[form]['M3'].mean().to_numpy(copy=True)
        bindex=list(model.params.index).index('budget')
        xref[bindex]=28 if j==0 else np.log(28)
        xg=np.tile(xref,(len(grid),1))
        xg[:,bindex]=grid if j==0 else np.log(grid)
        critical=stats.t.ppf(.975,model.df_resid)
        if j==0:
            denominator=float(xref@beta);numerator=xg@beta
            if denominator<=0:raise ValueError('Nonpositive reference level')
            index=100*numerator/denominator
            gradient=100*(xg*denominator-numerator[:,None]*xref)/denominator**2
            se=np.sqrt(np.einsum('ij,jk,ik->i',gradient,cov,gradient))
            lo=index-critical*se;hi=index+critical*se
        else:
            difference=xg-xref
            log_ratio=difference@beta
            se=np.sqrt(np.maximum(np.einsum('ij,jk,ik->i',difference,cov,difference),0))
            index=100*np.exp(log_ratio)
            lo=100*np.exp(log_ratio-critical*se);hi=100*np.exp(log_ratio+critical*se)
        ax.fill_between(grid,lo,hi,color=COLORS[j],alpha=.12,linewidth=0)
        ax.plot(grid,index,color=COLORS[j],lw=1.8,label=form)
    ax.scatter([28],[100],color='#526070',s=18,zorder=4)
    ax.set_title('c  Adjusted relationship at a common reference',loc='left',weight='bold',pad=10)
    ax.set(xlabel='Budget (million)',ylabel='Fitted level index (28M = 100)')
    ax.legend(frameon=False,fontsize=8,loc='upper left')
    ax.xaxis.set_major_locator(MaxNLocator(4));ax.yaxis.set_major_locator(MaxNLocator(4))

    # Same-fold OOF errors on the original revenue scale; Q is an extension,
    # not silently substituted into the M3 effect plots.
    ax=axs[1,1]
    labels=['Linear: M0','Linear: M3','Linear: M3 + Q','Log: M0','Log: M3','Log: M3 + Q']
    measures=[extended[FORMS[0]]['M0_CV'],metrics[FORMS[0]],extended[FORMS[0]]['CV'],
              extended[FORMS[1]]['M0_CV'],metrics[FORMS[1]],extended[FORMS[1]]['CV']]
    for i,v in enumerate(measures):
        c=COLORS[i//3]
        ax.plot([v['MAE'],v['RMSE']],[i,i],color=c,lw=1.3,alpha=.6)
        ax.scatter(v['MAE'],i,color=c,s=32,zorder=3)
        ax.scatter(v['RMSE'],i,facecolors='white',edgecolors=c,marker='s',s=32,zorder=3)
        ax.text(v['RMSE']+4,i,f"{v['MAE']:.1f} / {v['RMSE']:.1f}",va='center',fontsize=7.7)
    ax.set_yticks(range(6),labels);ax.set_ylim(5.6,-.9)
    ax.set_xlim(65,max(z['RMSE'] for z in measures)+65)
    ax.set_title('d  Five-fold CV: MAE / RMSE',loc='left',weight='bold',pad=10)
    ax.set_xlabel('Revenue error (million; lower is better)')
    ax.legend(handles=[Line2D([],[],marker='o',ls='',color='#526070',label='MAE'),
                       Line2D([],[],marker='s',ls='',markerfacecolor='white',color='#526070',label='RMSE')],
              ncol=2,frameon=False,fontsize=8,loc='upper left')
    ax.xaxis.set_major_locator(MaxNLocator(4))
    fig.text(.075,.022,
             f"M0/M1: n = {len(d):,}; M2/M3: n = {len(complete):,} (ID 48382 has no recorded genre). HC3 95% CIs.\n"
             f"CV uses the same {len(complete):,} genre-complete movies and folds for every model; training-only smearing for log models.\n"
             f"M3 negative CV predictions: {metrics['Linear-Linear']['negative_pct']:.1f}% (linear), {metrics['Log-Log']['negative_pct']:.1f}% (log). Q adds squared budget or ln-budget.\n"
             "M1 to M2 changes both covariates and sample. R² applies to each response scale. These are associations, not causal effects.",
             fontsize=7.2,color='#647080',linespacing=1.4)
    save(fig,out,'04_budget_models.png')


def plot_effects(model,genres,out):
    g=effect_table(model,['genre_'+x for x in genres])
    g['label']=g.term.str.removeprefix('genre_')
    g=g.sort_values('pct').reset_index(drop=True)
    months=effect_table(model,[f'month_{i}' for i in range(2,13)])
    month_p=joint_test(model,months.term.tolist());genre_p=joint_test(model,g.term.tolist())
    fig,axs=plt.subplots(1,2,figsize=(11,7))
    fig.subplots_adjust(left=.14,right=.985,bottom=.17,top=.845,wspace=.34)
    header(fig,'Genres and release months retain adjusted associations',
           f"Log-log M3  |  {int(model.nobs):,} genre-complete movies  |  ID 48382 excluded only from genre models")
    ax=axs[0]
    pos=np.arange(len(g))
    ax.barh(pos,g.pct,color=COLORS[0],height=.55,alpha=.65)
    ax.errorbar(g.pct,pos,xerr=[g.pct-g.pct_lo,g.pct_hi-g.pct],fmt='none',
                color='#364251',elinewidth=1,capsize=2)
    ax.axvline(0,color='#87929D',lw=.8)
    ax.set_yticks(pos,g.label)
    ax.set_xlabel('Adjusted revenue difference (%)')
    ax.set_title('a  Genre label: present vs. absent',loc='left',weight='bold',pad=12)
    ax.grid(axis='y',visible=False)
    ax.xaxis.set_major_locator(MaxNLocator(5))
    ax.text(.03,.985,'Joint Wald p < 0.001' if genre_p<.001 else f'Joint Wald p = {genre_p:.3f}',
            transform=ax.transAxes,ha='left',va='top',fontsize=8,color='#526070')
    ax.margins(y=.055)

    ax=axs[1]
    x=np.arange(1,13)
    effect=np.r_[0,months.pct.to_numpy()]
    lo=np.r_[0,months.pct_lo.to_numpy()];hi=np.r_[0,months.pct_hi.to_numpy()]
    ax.fill_between(x,lo,hi,color=COLORS[0],alpha=.18,linewidth=0)
    ax.plot(x,effect,color=COLORS[0],marker='o',ms=4,lw=1.8)
    ax.scatter([1],[0],color='#687582',marker='s',s=30,zorder=4)
    ax.axhline(0,color='#87929D',ls='--',lw=.8)
    ax.set_xticks(x,['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'],rotation=45)
    ax.set_xlim(.7,12.3)
    ax.set_title('b  Release month: January reference',loc='left',weight='bold',pad=12)
    ax.set_ylabel('Adjusted revenue difference (%)')
    ax.set_xlabel('Release month (categorical)')
    ax.text(.03,.985,'Joint Wald p < 0.001' if month_p<.001 else f'Joint Wald p = {month_p:.3f}',
            transform=ax.transAxes,ha='left',va='top',fontsize=8,color='#526070')
    fig.text(.075,.035,f"Overall sample: 3,720; M3: {int(model.nobs):,} with observed genres. Missing genres are not coded as absence.\nPercentages compare geometric fitted levels. Pointwise 95% HC3 intervals; January reference. No causal interpretation.",
             fontsize=7.8,color='#647080',linespacing=1.5)
    save(fig,out,'05_genre_month_effects.png')
    return g,months,{'genres':genre_p,'months':month_p}


def plot_checks(d,models,sensitivity,genres,extended,out):
    fig,axs=plt.subplots(2,2,figsize=(11,7.8))
    fig.subplots_adjust(left=.075,right=.985,bottom=.16,top=.85,hspace=.48,wspace=.28)
    header(fig,'Diagnostics and sensitivity qualify the conclusions',
           f"Overall n = {len(d):,}  |  M3 uses {int(models[FORMS[0]]['M3'].nobs):,} genre-complete movies  |  Revenue sensitivity checks")
    residuals=[models[f]['M3'].get_influence().resid_studentized_internal for f in FORMS]
    lower=min(float(r.min()) for r in residuals)-.6;upper=max(float(r.max()) for r in residuals)+.6
    for j,form in enumerate(FORMS):
        ax=axs[0,j];m=models[form]['M3'];fitted=np.asarray(m.fittedvalues);r=residuals[j]
        ax.scatter(fitted,r,color=COLORS[j],s=8,alpha=.25,linewidths=0)
        smooth=lowess(r,fitted,frac=.35,it=1,return_sorted=True)
        ax.plot(smooth[:,0],smooth[:,1],color=RED,lw=1.7)
        ax.axhline(0,color='#87929D',ls='--',lw=.8)
        ax.set_ylim(lower,upper)
        ax.set_title(f"{'ab'[j]}  {form}: M3 residuals",loc='left',weight='bold',pad=10)
        ax.set_ylabel('Studentized residual')
        ax.set_xlabel('Fitted revenue (million)' if j==0 else 'Fitted ln(Revenue / million)')
        ax.xaxis.set_major_locator(MaxNLocator(4));ax.yaxis.set_major_locator(MaxNLocator(4))
        bp=het_breuschpagan(m.resid,m.model.exog,robust=True)
        ptext='BP p < 0.001' if bp[1]<.001 else f'BP p = {bp[1]:.3f}'
        ax.text(.97,.95,ptext,transform=ax.transAxes,ha='right',va='top',fontsize=8.3,color='#526070')

    ax=axs[1,0]
    for j,form in enumerate(FORMS):
        beta=np.array([m.params['budget'] for m in sensitivity[form]])
        relative=100*(beta/beta[0]-1)
        ax.plot(range(3),relative,color=COLORS[j],marker='o',lw=1.8,ms=5,label=form)
    ax.set_xticks(range(3),[f"{label}\nn={int(m.nobs):,}" for label,m in zip(['All','>=50k','>=100k'],sensitivity[FORMS[0]])])
    ax.set_xlim(-.12,2.12)
    ax.set_xlabel('Revenue retained')
    ax.set_ylabel('Change in budget slope (%)')
    ax.set_title('c  Budget association under revenue filters',loc='left',weight='bold',pad=10)
    ax.legend(frameon=False,fontsize=8,loc='lower left')
    ax.yaxis.set_major_locator(MaxNLocator(4))

    # Compare every modeled genre/month point estimate instead of selecting only
    # significant or visually convenient coefficients.
    ax=axs[1,1]
    terms=['genre_'+g for g in genres]+[f'month_{i}' for i in range(2,13)]
    full=sensitivity['Log-Log'][0];filtered=sensitivity['Log-Log'][2]
    v1=100*np.expm1(full.params.loc[terms]);v2=100*np.expm1(filtered.params.loc[terms])
    mn=min(float(v1.min()),float(v2.min()))-8;mx=max(float(v1.max()),float(v2.max()))+8
    ax.plot([mn,mx],[mn,mx],color='#87929D',ls='--',lw=1)
    n=len(genres)
    ax.scatter(v1.iloc[:n],v2.iloc[:n],color=COLORS[0],s=30,alpha=.85,label='Genres')
    ax.scatter(v1.iloc[n:],v2.iloc[n:],color=COLORS[1],s=32,marker='^',alpha=.85,label='Months')
    # Label the three largest point-estimate changes with short connectors.
    changes=np.abs(v2-v1).sort_values(ascending=False).index[:3]
    for k,term in enumerate(changes):
        name=term.removeprefix('genre_') if term.startswith('genre_') else 'Month '+term.removeprefix('month_')
        align_right=v1.loc[term]>(mn+mx)/2
        ax.annotate(name,(v1.loc[term],v2.loc[term]),xytext=(-12 if align_right else 8,[12,-15,21][k]),
                    textcoords='offset points',ha='right' if align_right else 'left',fontsize=7.5,
                    arrowprops={'arrowstyle':'-','color':'#87929D','lw':.6})
    ax.set_xlim(mn,mx);ax.set_ylim(mn,mx)
    ax.set_title('d  Log-log M3: full vs. revenue >=100k',loc='left',weight='bold',pad=10)
    ax.set_xlabel('Full-sample effect (%)');ax.set_ylabel('Filtered-sample effect (%)')
    ax.legend(frameon=False,fontsize=8,loc='upper left')
    ax.xaxis.set_major_locator(MaxNLocator(4));ax.yaxis.set_major_locator(MaxNLocator(4))
    fig.text(.075,.031,'LOWESS lines diagnose remaining structure. HC3 does not eliminate heteroscedasticity. Revenue filters are sensitivity checks.\nPanel d compares point estimates only; proximity to the diagonal does not prove statistical equivalence.',
             fontsize=7.7,color='#647080',linespacing=1.5)
    save(fig,out,'06_model_checks.png')


def main(input_path,out):
    out.mkdir(parents=True,exist_ok=True)
    style()
    d,designs,counts,genres,rare=prepare(input_path)
    models=fit_models(d,designs)
    metrics,sensitivity,extended=numerical_analysis(d,designs,models)
    plot_budget(d,designs,models,metrics,extended,out)
    g,months,joints=plot_effects(models['Log-Log']['M3'],genres,out)
    plot_checks(d,models,sensitivity,genres,extended,out)
    summary={form:{step:{'n':int(m.nobs),'budget':float(m.params['budget']),
                         'budget_CI':m.conf_int().loc['budget'].tolist(),'adj_R2_own_scale':float(m.rsquared_adj)}
                    for step,m in steps.items()} for form,steps in models.items()}
    print(json.dumps({'n':len(d),'models':summary,'M3_CV_original_scale':metrics,'quadratic_check':extended,
                      'log_log_joint_tests':joints,'log_log_genres':g.to_dict('records'),
                      'log_log_months':months.to_dict('records'),
                      'budget_sensitivity':{f:[float(m.params['budget']) for m in ms] for f,ms in sensitivity.items()},
                      'rare_genres_not_separately_modeled':rare},ensure_ascii=True,indent=2))
    print('\nInterpretation and limits:')
    print('Controls: pre-1980 / decades; English vs non-English; US / non-US / unknown production country.')
    print('No release-year restriction or inflation adjustment. M0/M1: 3720; M2/M3: 3719 genre-complete cases. ID 48382 is retained in budget-only/control models.')
    print('Genres use multiple binary labels, selected by frequency >=30 before modeling, not by significance.')
    print('Figure 05 uses log-log M3 for relative association interpretation; raw-scale CV favors the linear benchmark.')
    print('This choice is not evidence that log-log M3 is the unique best model. Q is an explored extension only.')
    print('R2 cannot be compared across response scales; random CV is not a future-year forecast.')
    print('Log-model CV uses training-only global smearing, which may be biased under heteroscedasticity.')
    print('Genre and month intervals are pointwise, not simultaneous; BH-adjusted individual p-values are printed above.')
    print('Residual curvature and heteroscedasticity remain. A significant Q term does not guarantee better prediction.')
    print('Low revenue is not proof of error; models are observational associations, not causal investment returns.')
    print('Observations are treated as independent; no director, studio or franchise cluster correction is used.')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input',type=Path,default=Path(__file__).resolve().parent.parent/'tmdb_6000_combined_filtered.csv')
    parser.add_argument('--output',type=Path,default=Path(__file__).resolve().parent)
    args=parser.parse_args()
    main(args.input.resolve(),args.output.resolve())
